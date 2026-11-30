from __future__ import annotations

import random
import re
import tempfile
import unittest
from pathlib import Path

from control import Recording, Runtime

OBJECTS_SCHEMA = "lvgl-verify-loop-objects-v1"
PROBE_APP = "objects_probe"
BUTTON_CENTER = (140, 134)
CB_LINE = re.compile(r"^\[probe\] cb (\S+) (?:0x)?([0-9a-fA-F]+)$")

TYPE_FIELDS = (
    "i",
    "parent",
    "path",
    "klass",
    "rect",
    "visible",
    "name",
    "text",
    "value",
    "checked",
    "events",
)
EVENT_FIELDS = ("code", "code_name", "cb", "user_data")


def read_ndjson(path: str | Path) -> list[dict]:
    import json

    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def frame_numbers(recording: Recording) -> list[int]:
    return [
        row["frame_no"]
        for row in recording.timeline()
        if row.get("type") == "frame"
    ]


def by_path(row: dict) -> dict[str, dict]:
    return {item["path"]: item for item in row["objects"]}


def children(row: dict, parent: str) -> list[dict]:
    index = {item["path"]: item["i"] for item in row["objects"]}
    return [item for item in row["objects"] if item["parent"] == index[parent]]


def probe_addresses(log_text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for line in log_text.splitlines():
        match = CB_LINE.match(line)
        if match is not None:
            found[match.group(1)] = "0x" + format(int(match.group(2), 16), "x")
    return found


class ObjectsSnapshotTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.sessions_root = Path(self._tmp.name) / "sessions"

    def _runtime(self, **kwargs) -> Runtime:
        options = {
            "lvgl": "9.6",
            "build": True,
            "app": PROBE_APP,
            "sessions_root": self.sessions_root,
            "record_changed_only": False,
        }
        options.update(kwargs)
        return Runtime(**options)

    def _record(self) -> Runtime:
        rt = self._runtime()
        self.addCleanup(rt.stop)
        rt.start()
        rt.pointer("down", *BUTTON_CENTER)
        rt.pointer("up", *BUTTON_CENTER)
        rt.wait(ms=32)
        rt.stop()
        return rt

    def test_every_retained_frame_writes_one_objects_row(self) -> None:
        rt = self._record()
        recording = Recording.open(rt.session_dir)
        path = rt.session_dir / "objects.ndjson"
        self.assertTrue(path.is_file(), "objects.ndjson is missing")
        rows = read_ndjson(path)

        self.assertEqual(len(rows), len(recording.frames))
        self.assertEqual(
            [row["frame_no"] for row in rows], frame_numbers(recording)
        )
        for row in rows:
            self.assertEqual(row["schema"], OBJECTS_SCHEMA)
            self.assertIsInstance(row["t_ms"], int)
            self.assertEqual(row["object_count"], len(row["objects"]))
            self.assertGreater(row["object_count"], 0)
            for item in row["objects"]:
                self.assertEqual(tuple(item), TYPE_FIELDS)
                self.assertIsInstance(item["i"], int)
                self.assertIsInstance(item["parent"], int)
                self.assertTrue(
                    item["visible"] is True or item["visible"] is False
                )
                self.assertEqual(len(item["rect"]), 4)
                for value in item["rect"]:
                    self.assertIsInstance(value, int)
                self.assertIsInstance(item["path"], str)
                self.assertTrue(item["path"])
                self.assertIsInstance(item["klass"], str)
                for event in item["events"]:
                    self.assertEqual(tuple(event), EVENT_FIELDS)
                    self.assertIsInstance(event["code"], int)
                    self.assertRegex(event["cb"], r"^0x[0-9a-f]+$")

    def test_named_objects_keep_their_parent_chain_and_geometry(self) -> None:
        rt = self._record()
        row = read_ndjson(rt.session_dir / "objects.ndjson")[-1]
        objects = by_path(row)

        screen = objects["probe_screen"]
        self.assertEqual(screen["parent"], -1)
        self.assertEqual(screen["rect"], [0, 0, 800, 600])

        panel = objects["probe_screen/probe_panel"]
        self.assertEqual(
            objects[
                next(
                    item["path"]
                    for item in row["objects"]
                    if item["i"] == panel["parent"]
                )
            ]["name"],
            "probe_screen",
        )
        self.assertEqual(panel["rect"], [24, 24, 400, 260])

        button = objects["probe_screen/probe_panel/probe_button"]
        self.assertEqual(button["klass"], "lv_button")
        self.assertEqual(button["rect"], [62, 110, 160, 48])

        label_path = "probe_screen/probe_panel/probe_button/probe_button_label"
        self.assertIn(label_path, objects)
        self.assertEqual(objects[label_path]["text"], "Click")

        slider = objects["probe_screen/probe_panel/probe_slider"]
        self.assertEqual(slider["value"], 40)
        direct = [
            item["path"] for item in children(row, "probe_screen/probe_panel")
        ]
        self.assertEqual(
            direct,
            [
                "probe_screen/probe_panel/probe_title",
                "probe_screen/probe_panel/probe_button",
                "probe_screen/probe_panel/probe_slider",
            ],
        )

    def test_unnamed_objects_get_synthesized_class_segments(self) -> None:
        rt = self._record()
        row = read_ndjson(rt.session_dir / "objects.ndjson")[-1]
        objects = by_path(row)
        synthesized = [
            path for path in objects if "#" in path.rsplit("/", 1)[-1]
        ]
        self.assertTrue(synthesized, "expected at least one synthetic segment")
        for path in synthesized:
            self.assertRegex(path.rsplit("/", 1)[-1], r"^lv_[a-z_]+#\d+$")

    def test_hidden_objects_are_flagged_not_dropped(self) -> None:
        rt = self._record()
        row = read_ndjson(rt.session_dir / "objects.ndjson")[-1]
        hidden = by_path(row)["probe_screen/probe_hidden"]
        self.assertIs(hidden["visible"], False)
        plain = by_path(row)["probe_screen/probe_unbound"]
        self.assertIs(plain["visible"], True)

    def test_probe_callbacks_match_the_snapshot_addresses(self) -> None:
        rt = self._record()
        recording = Recording.open(rt.session_dir)
        expected = probe_addresses(recording.log())
        self.assertEqual(set(expected), {"probe_click_cb", "probe_value_cb"})

        row = read_ndjson(rt.session_dir / "objects.ndjson")[-1]
        objects = by_path(row)
        button = objects["probe_screen/probe_panel/probe_button"]
        slider = objects["probe_screen/probe_panel/probe_slider"]
        self.assertEqual(
            [(event["code_name"], event["cb"]) for event in button["events"]],
            [("LV_EVENT_CLICKED", expected["probe_click_cb"])],
        )
        self.assertEqual(
            [(event["code_name"], event["cb"]) for event in slider["events"]],
            [("LV_EVENT_VALUE_CHANGED", expected["probe_value_cb"])],
        )
        self.assertEqual(button["events"][0]["user_data"], "0x0")

    def test_ready_reports_the_module_base_for_address_math(self) -> None:
        rt = self._runtime()
        self.addCleanup(rt.stop)
        rt.start()
        ready = rt.ready or {}
        self.assertRegex(ready["module_base"], r"^0x[0-9a-f]+$")
        self.assertGreater(int(ready["module_base"], 16), 0)

    def test_rows_follow_the_retained_frame_order_and_are_well_formed(
        self,
    ) -> None:
        rt = self._runtime()
        self.addCleanup(rt.stop)
        rt.start()
        rt.tick(16)
        rt.pointer("down", *BUTTON_CENTER)
        rt.pointer("up", *BUTTON_CENTER)
        rt.wait(ms=64)
        rt.stop()

        rows = read_ndjson(rt.session_dir / "objects.ndjson")
        numbers = [row["frame_no"] for row in rows]
        self.assertEqual(numbers, sorted(numbers))
        self.assertEqual(len(numbers), len(set(numbers)))

        rng = random.Random(20261130)
        for row in rows:
            paths = [item["path"] for item in row["objects"]]
            self.assertEqual(len(paths), len(set(paths)), "duplicate path")
            for index, item in enumerate(row["objects"]):
                self.assertLess(item["parent"], item["i"])
                if index == 0:
                    self.assertEqual(item["parent"], -1)
                else:
                    self.assertGreaterEqual(item["parent"], 0)
            sample = rng.sample(row["objects"], k=min(5, len(paths)))
            for item in sample:
                x, y, width, height = item["rect"]
                self.assertGreaterEqual(width, 0)
                self.assertGreaterEqual(height, 0)
                self.assertLessEqual(x + width, 800)
                self.assertLessEqual(y + height, 600)


if __name__ == "__main__":
    unittest.main()
