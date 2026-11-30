from __future__ import annotations

import json
import random
import tempfile
import unittest
from pathlib import Path

from control import objects


def object_row(index: int, parent: int, path: str, rect: list[int], **extra):
    item = {
        "i": index,
        "parent": parent,
        "path": path,
        "klass": "lv_obj",
        "rect": rect,
        "visible": True,
        "name": None,
        "text": None,
        "value": None,
        "checked": None,
        "events": [],
    }
    item.update(extra)
    return item


def frame_row(frame_no: int, items: list[dict]) -> dict:
    return {
        "schema": objects.OBJECTS_SCHEMA,
        "frame_no": frame_no,
        "t_ms": frame_no * 16,
        "objects": items,
        "object_count": len(items),
        "objects_truncated": False,
        "events_truncated": False,
    }


def read_ndjson(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


class ObjectsReadTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def _write(self, rows: list[dict], name: str = "objects.ndjson") -> Path:
        path = self.root / name
        path.write_text(
            "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
        )
        return path

    def test_missing_file_reads_as_empty(self) -> None:
        self.assertEqual(
            objects.read_objects(self.root / "objects.ndjson"), []
        )

    def test_rows_are_validated_and_sorted(self) -> None:
        rows = [
            frame_row(2, [object_row(0, -1, "screen", [0, 0, 10, 10])]),
            frame_row(1, [object_row(0, -1, "screen", [0, 0, 10, 10])]),
        ]
        path = self._write(rows)
        loaded = objects.read_objects(path)
        self.assertEqual([row["frame_no"] for row in loaded], [1, 2])
        self.assertEqual(objects.frame_of(loaded, 2)["frame_no"], 2)
        self.assertIsNone(objects.frame_of(loaded, 9))

    def test_bad_schema_is_rejected(self) -> None:
        path = self._write(
            [dict(frame_row(1, []), schema="lvgl-verify-loop-objects-v0")]
        )
        with self.assertRaises(ValueError):
            objects.read_objects(path)

    def test_object_index_is_keyed_by_path(self) -> None:
        row = frame_row(
            1,
            [
                object_row(0, -1, "screen", [0, 0, 100, 100]),
                object_row(1, 0, "screen/panel", [10, 10, 50, 50]),
            ],
        )
        index = objects.object_index(row)
        self.assertEqual(sorted(index), ["screen", "screen/panel"])
        self.assertEqual(index["screen/panel"]["i"], 1)

    def test_effective_visibility_follows_the_parent_chain(self) -> None:
        row = frame_row(
            1,
            [
                object_row(0, -1, "screen", [0, 0, 100, 100]),
                object_row(
                    1, 0, "screen/hidden_panel", [0, 0, 50, 50], visible=False
                ),
                object_row(2, 1, "screen/hidden_panel/child", [0, 0, 10, 10]),
            ],
        )
        self.assertTrue(objects.effective_visible(row, "screen"))
        self.assertFalse(objects.effective_visible(row, "screen/hidden_panel"))
        self.assertFalse(
            objects.effective_visible(row, "screen/hidden_panel/child")
        )

    def test_breadcrumb_lists_every_segment(self) -> None:
        self.assertEqual(
            objects.breadcrumb("screen/feed/row/button"),
            ["screen", "feed", "row", "button"],
        )
        self.assertEqual(objects.breadcrumb(""), [])


class HitTestTest(unittest.TestCase):
    def test_deepest_and_smallest_wins(self) -> None:
        row = frame_row(
            1,
            [
                object_row(0, -1, "screen", [0, 0, 800, 600]),
                object_row(1, 0, "screen/panel", [10, 10, 300, 300]),
                object_row(2, 0, "screen/sibling", [10, 10, 100, 100]),
                object_row(3, 1, "screen/panel/button", [20, 20, 80, 40]),
            ],
        )
        hit = objects.hit_test(row, 50, 35)
        self.assertEqual(hit["path"], "screen/panel/button")

    def test_deeper_object_wins_over_smaller_sibling(self) -> None:
        row = frame_row(
            1,
            [
                object_row(0, -1, "screen", [0, 0, 800, 600]),
                object_row(1, 0, "screen/small_top", [0, 0, 20, 20]),
                object_row(2, 0, "screen/container", [0, 0, 400, 400]),
                object_row(
                    3, 2, "screen/container/big_child", [0, 0, 300, 300]
                ),
            ],
        )
        self.assertEqual(
            objects.hit_test(row, 10, 10)["path"],
            "screen/container/big_child",
        )

    def test_blank_point_falls_back_to_the_root(self) -> None:
        row = frame_row(
            1,
            [
                object_row(0, -1, "screen", [0, 0, 100, 100]),
                object_row(1, 0, "screen/panel", [10, 10, 20, 20]),
            ],
        )
        self.assertEqual(objects.hit_test(row, 500, 500)["path"], "screen")

    def test_hidden_objects_are_never_hit(self) -> None:
        row = frame_row(
            1,
            [
                object_row(0, -1, "screen", [0, 0, 100, 100]),
                object_row(
                    1, 0, "screen/panel", [10, 10, 20, 20], visible=False
                ),
            ],
        )
        self.assertEqual(objects.hit_test(row, 15, 15)["path"], "screen")

    def test_hit_test_matches_a_brute_force_reference_property(self) -> None:
        rng = random.Random(20261130)
        for _ in range(200):
            items = [object_row(0, -1, "screen", [0, 0, 200, 200])]
            for index in range(1, 9):
                parent = rng.choice([0, *range(0, index)])
                if parent >= index:
                    parent = 0
                x = rng.randint(0, 180)
                y = rng.randint(0, 180)
                width = rng.randint(1, 199 - x)
                height = rng.randint(1, 199 - y)
                items.append(
                    object_row(
                        index,
                        parent,
                        f"{items[parent]['path']}/n{index}",
                        [x, y, width, height],
                        visible=rng.random() > 0.2,
                    )
                )
            row = frame_row(1, items)
            x = rng.randint(0, 199)
            y = rng.randint(0, 199)
            depth = {0: 0}
            for item in items[1:]:
                depth[item["i"]] = depth[item["parent"]] + 1
            candidates = [
                item
                for item in items
                if objects.effective_visible(row, item["path"])
                and item["rect"][0] <= x < item["rect"][0] + item["rect"][2]
                and item["rect"][1] <= y < item["rect"][1] + item["rect"][3]
            ]
            hit = objects.hit_test(row, x, y)
            if not candidates:
                self.assertEqual(hit["path"], "screen")
                continue
            expected = min(
                candidates,
                key=lambda item: (
                    -depth[item["i"]],
                    item["rect"][2] * item["rect"][3],
                ),
            )
            self.assertEqual(hit["path"], expected["path"])

    def test_hit_test_is_idempotent(self) -> None:
        row = frame_row(
            1,
            [
                object_row(0, -1, "screen", [0, 0, 100, 100]),
                object_row(1, 0, "screen/panel", [10, 10, 20, 20]),
            ],
        )
        first = objects.hit_test(row, 15, 15)
        second = objects.hit_test(row, 15, 15)
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
