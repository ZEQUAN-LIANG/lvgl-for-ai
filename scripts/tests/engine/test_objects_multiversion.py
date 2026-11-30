from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import paths
from control import Recording, Runtime

PROBE_APP = "objects_probe"
BUTTON_CENTER = (140, 134)
VERSIONS = ("9.4", "8.4", "9.1")


def read_ndjson(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def objects_by_name(row: dict) -> dict[str, dict]:
    return {item["name"]: item for item in row["objects"] if item["name"]}


def object_summary(row: dict) -> dict[str, object]:
    return {
        "frame_no": row["frame_no"],
        "object_count": row["object_count"],
        "objects_truncated": row["objects_truncated"],
        "events_truncated": row["events_truncated"],
        "names": sorted(
            item["name"] for item in row["objects"] if item["name"]
        ),
        "event_codes": {
            item["path"]: [event["code"] for event in item["events"]]
            for item in row["objects"]
            if item["events"]
        },
        "event_names": sorted(
            event["code_name"]
            for item in row["objects"]
            for event in item["events"]
            if event["code_name"]
        ),
    }


class ObjectsSnapshotMultiVersionTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.sessions_root = Path(self._tmp.name) / "sessions"
        self.summaries: dict[str, dict] = {}

    def _record(self, version: str) -> Runtime:
        source = paths.lvgl_src_for(version)
        self.assertTrue(
            source.is_dir(),
            f"LVGL {version} source is missing at {source}; install it with "
            "scripts/fetch_lvgl.py or use the gitee clone fallback",
        )
        rt = Runtime(
            lvgl=version,
            build=True,
            app=PROBE_APP,
            sessions_root=self.sessions_root,
            record_changed_only=False,
        )
        self.addCleanup(rt.stop)
        rt.start()
        rt.pointer("down", *BUTTON_CENTER)
        rt.pointer("up", *BUTTON_CENTER)
        rt.wait(ms=32)
        rt.stop()
        return rt

    def test_every_version_writes_readable_object_rows(self) -> None:
        for version in VERSIONS:
            with self.subTest(version=version):
                rt = self._record(version)
                recording = Recording.open(rt.session_dir)
                rows = read_ndjson(rt.session_dir / "objects.ndjson")
                self.assertEqual(len(rows), len(recording.frames))
                row = rows[-1]
                self.assertGreater(row["object_count"], 0)
                self.assertEqual(row["object_count"], len(row["objects"]))
                self.assertEqual(
                    [item["i"] for item in row["objects"]],
                    list(range(row["object_count"])),
                )
                for item in row["objects"]:
                    self.assertIn("events", item)
                    self.assertIsInstance(item["rect"], list)
                    self.assertEqual(len(item["rect"]), 4)
                self.summaries[version] = object_summary(row)

    def test_clicked_binding_is_visible_on_every_version(self) -> None:
        for version in VERSIONS:
            with self.subTest(version=version):
                rt = self._record(version)
                row = read_ndjson(rt.session_dir / "objects.ndjson")[-1]
                with_events = [
                    item for item in row["objects"] if item["events"]
                ]
                self.assertEqual(
                    len(with_events),
                    2,
                    f"{version}: expected the button and slider bindings",
                )
                codes = sorted(
                    event["code"]
                    for item in with_events
                    for event in item["events"]
                )
                self.assertEqual(codes, sorted(codes))
                for item in with_events:
                    for event in item["events"]:
                        self.assertRegex(event["cb"], r"^0x[0-9a-f]+$")
                        self.assertNotEqual(int(event["cb"], 16), 0)

    def test_event_semantics_match_across_versions(self) -> None:
        for version in VERSIONS:
            with self.subTest(version=version):
                if version not in self.summaries:
                    rt = self._record(version)
                    row = read_ndjson(rt.session_dir / "objects.ndjson")[-1]
                    self.summaries[version] = object_summary(row)
        base = self.summaries[VERSIONS[0]]
        for version in VERSIONS[1:]:
            summary = self.summaries[version]
            self.assertEqual(
                len(summary["event_codes"]),
                len(base["event_codes"]),
                f"{version}: binding count differs from {VERSIONS[0]}",
            )
            self.assertEqual(
                summary["event_names"],
                base["event_names"],
                f"{version}: event names differ from {VERSIONS[0]}",
            )

    def test_named_objects_survive_on_9_4_and_fall_back_on_legacy(
        self,
    ) -> None:
        nine_four = self._record("9.4")
        row = read_ndjson(nine_four.session_dir / "objects.ndjson")[-1]
        self.assertIn(
            "probe_screen/probe_panel/probe_button",
            {item["path"] for item in row["objects"]},
        )

        for version in ("8.4", "9.1"):
            with self.subTest(version=version):
                rt = self._record(version)
                row = read_ndjson(rt.session_dir / "objects.ndjson")[-1]
                paths_seen = [item["path"] for item in row["objects"]]
                self.assertTrue(paths_seen)
                for path in paths_seen:
                    self.assertRegex(
                        path,
                        r"^(lv_[a-z_]+#\d+)(/lv_[a-z_]+#\d+)*$",
                        f"{version}: legacy objects must use synthetic paths",
                    )
                classes = {item["klass"] for item in row["objects"]}
                self.assertTrue(classes)
                for klass in classes:
                    self.assertRegex(klass, r"^lv_[a-z_]+$")


if __name__ == "__main__":
    unittest.main()
