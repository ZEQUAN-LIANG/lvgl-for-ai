from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.tests import web_support
from scripts.tests.session_fixtures import make_session


class InspectApiTest(unittest.TestCase):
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
        self.session = make_session(
            self.root / "sessions",
            name="20260102-030405-abcd",
            with_objects=True,
            with_bindings=True,
        )
        self.harness = web_support.WebHarness(
            sessions_root=self.root / "sessions"
        )
        self.addCleanup(self.harness.close)

    def test_objects_endpoint_returns_one_frame(self) -> None:
        status, _, payload = self.harness.json(
            "GET", f"/api/sessions/{self.session.name}/objects?frame=1"
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["frame_no"], 1)
        self.assertEqual(payload["object_count"], 2)
        self.assertEqual(
            [item["path"] for item in payload["objects"]],
            ["screen", "screen/btn"],
        )

    def test_objects_endpoint_rejects_unknown_frame(self) -> None:
        status, _, payload = self.harness.json(
            "GET", f"/api/sessions/{self.session.name}/objects?frame=99"
        )
        self.assertEqual(status, 404)
        self.assertEqual(payload["error"]["code"], "unknown_frame")

    def test_bindings_get_returns_descriptions_and_diff(self) -> None:
        status, _, payload = self.harness.json(
            "GET", f"/api/sessions/{self.session.name}/bindings"
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["app"], "coffee")
        self.assertIn("descriptions", payload)
        self.assertIn("diff", payload)
        self.assertTrue(payload["can_edit"])

    def test_bindings_post_persists_to_the_app_file(self) -> None:
        body = {
            "app": "coffee",
            "business": "应用说明",
            "objects": {
                "screen/btn": {
                    "alias": "按钮",
                    "key": True,
                    "bindings": [
                        {
                            "event": "LV_EVENT_CLICKED",
                            "business": "点击要打印",
                            "effect": "",
                            "comments": [],
                        }
                    ],
                }
            },
        }
        status, _, payload = self.harness.json(
            "POST",
            f"/api/sessions/{self.session.name}/bindings",
            payload=body,
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["app"], "coffee")
        stored = json.loads(
            (self.bindings_root / "coffee.json").read_text(encoding="utf-8")
        )
        self.assertEqual(stored["business"], "应用说明")

    def test_bindings_comment_appends(self) -> None:
        status, _, payload = self.harness.json(
            "POST",
            f"/api/sessions/{self.session.name}/bindings/comment",
            payload={
                "app": "coffee",
                "path": "screen/btn",
                "event": "LV_EVENT_CLICKED",
                "text": "点了没反应",
            },
        )
        self.assertEqual(status, 200)
        stored = json.loads(
            (self.bindings_root / "coffee.json").read_text(encoding="utf-8")
        )
        comments = stored["objects"]["screen/btn"]["bindings"][0]["comments"]
        self.assertEqual(comments[-1]["text"], "点了没反应")

    def test_bindings_reject_invalid_payload(self) -> None:
        status, _, payload = self.harness.json(
            "POST",
            f"/api/sessions/{self.session.name}/bindings",
            payload={"app": "Bad App", "objects": {}},
        )
        self.assertEqual(status, 400)
        self.assertIn("code", payload["error"])

    def test_bindings_are_read_only_for_sessions_without_a_recording(
        self,
    ) -> None:
        bare = make_session(
            self.root / "sessions",
            name="20260103-000000-beef",
            with_objects=False,
            with_timeline=False,
            with_frame_diffs=False,
            with_frames=False,
        )
        status, _, payload = self.harness.json(
            "GET", f"/api/sessions/{bare.name}/bindings"
        )
        self.assertEqual(status, 200)
        self.assertFalse(payload["can_edit"])


if __name__ == "__main__":
    unittest.main()
