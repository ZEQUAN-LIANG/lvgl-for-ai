from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from control import session_index
from control.evidence import INDEX_FIELDS
from scripts.tests.session_fixtures import make_session


class ObjectsAndBindingsIndexTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.bindings_root = self.root / "bindings"
        self.bindings_root.mkdir()
        patcher = mock.patch.dict(
            os.environ,
            {"LVGL_VERIFY_LOOP_BINDINGS_ROOT": str(self.bindings_root)},
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_index_reports_objects_and_bindings(self) -> None:
        session = make_session(
            self.root, with_objects=True, with_bindings=True
        )
        index = session_index(session)

        self.assertEqual(tuple(index), INDEX_FIELDS)
        self.assertEqual(index["objects"]["frames"], 1)
        self.assertEqual(index["objects"]["object_count_last"], 2)
        self.assertEqual(index["objects"]["events"], 1)
        self.assertIs(index["objects"]["truncated"], False)
        self.assertIn("objects", index["raw_files"])
        self.assertIn("bindings", index["raw_files"])

        bindings = index["bindings"]
        self.assertGreaterEqual(bindings["count"], 1)
        description = next(
            item
            for item in bindings["descriptions"]
            if item["path"] == "screen/btn"
        )
        self.assertEqual(description["event"], "LV_EVENT_CLICKED")
        self.assertEqual(description["business"], "click logs")
        self.assertIn(description["state"], {"ok", "stale_anchor"})
        self.assertIs(bindings["snapshot"], True)

    def test_descriptions_come_before_the_full_object_index(self) -> None:
        session = make_session(
            self.root, with_objects=True, with_bindings=True
        )
        index = session_index(session)
        fields = list(index)
        self.assertLess(
            fields.index("bindings"),
            len(fields),
        )
        self.assertEqual(
            set(index["bindings"]["descriptions"][0]),
            {
                "path",
                "event",
                "business",
                "effect",
                "comments",
                "state",
                "actual",
            },
        )
        self.assertEqual(
            set(index["objects"]),
            {
                "file",
                "frames",
                "object_count_last",
                "events",
                "truncated",
                "last_frame_no",
            },
        )

    def test_old_sessions_without_objects_still_open(self) -> None:
        session = make_session(self.root)
        index = session_index(session)
        self.assertEqual(index["objects"]["frames"], 0)
        self.assertIsNone(index["objects"]["file"])
        self.assertEqual(index["bindings"]["count"], 0)
        self.assertEqual(index["bindings"]["descriptions"], [])
        self.assertNotIn("objects", index["raw_files"])

    def test_unreadable_objects_file_degrades(self) -> None:
        session = make_session(self.root, with_objects=True)
        (session / "objects.ndjson").write_text("not json\n", encoding="utf-8")
        index = session_index(session)
        self.assertEqual(index["objects"].get("error"), "objects_unreadable")

    def test_bindings_without_a_snapshot_use_the_app_file(self) -> None:
        session = make_session(self.root, with_objects=True)
        index = session_index(session)
        self.assertEqual(index["bindings"]["count"], 0)
        self.assertIs(index["bindings"]["snapshot"], False)


if __name__ == "__main__":
    unittest.main()
