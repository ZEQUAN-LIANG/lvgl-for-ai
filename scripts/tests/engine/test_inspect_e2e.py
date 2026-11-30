from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import paths
from control import Runtime, session_index
from scripts.tests import web_support

PROBE_APP = "objects_probe"
BUTTON_CENTER = (140, 134)
BINDINGS_COMMENT = "点击后应该在 engine.log 里看到 clicked"


def read_ndjson(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


class InspectEndToEndTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.sessions_root = self.root / "sessions"
        self.bindings_root = self.root / "bindings"
        self.bindings_root.mkdir()
        patcher = mock.patch.dict(
            os.environ,
            {"LVGL_VERIFY_LOOP_BINDINGS_ROOT": str(self.bindings_root)},
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def _record(self) -> Runtime:
        rt = Runtime(
            lvgl="9.6",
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

    def test_one_recording_serves_cli_web_and_evidence_the_same_descriptions(
        self,
    ) -> None:
        rt = self._record()
        session = rt.session_dir

        rows = read_ndjson(session / "objects.ndjson")
        self.assertTrue(rows)
        bindings = next(
            item
            for row in rows
            for item in row["objects"]
            if item["path"].endswith("probe_button")
        )
        event = bindings["events"][0]
        self.assertEqual(event["code_name"], "LV_EVENT_CLICKED")

        bindings_path = self.bindings_root / f"{PROBE_APP}.json"
        self.assertFalse(bindings_path.is_file())

        harness = web_support.WebHarness(sessions_root=self.sessions_root)
        self.addCleanup(harness.close)
        status, _, payload = harness.json(
            "POST",
            f"/api/sessions/{session.name}/bindings/comment",
            payload={
                "app": PROBE_APP,
                "path": "probe_screen/probe_panel/probe_button",
                "event": "LV_EVENT_CLICKED",
                "text": BINDINGS_COMMENT,
            },
        )
        self.assertEqual(status, 200)
        self.assertTrue(bindings_path.is_file())

        status, _, web_bindings = harness.json(
            "GET", f"/api/sessions/{session.name}/bindings"
        )
        self.assertEqual(status, 200)
        description = next(
            item
            for item in web_bindings["descriptions"]
            if item["path"] == "probe_screen/probe_panel/probe_button"
        )
        self.assertIn(BINDINGS_COMMENT, description["comments"])

        index = session_index(session)
        index_description = next(
            item
            for item in index["bindings"]["descriptions"]
            if item["path"] == "probe_screen/probe_panel/probe_button"
        )
        self.assertEqual(
            index_description["comments"], description["comments"]
        )
        self.assertEqual(index_description["state"], description["state"])

        env = dict(os.environ)
        env["LVGL_VERIFY_LOOP_BINDINGS_ROOT"] = str(self.bindings_root)
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                str(paths.entrypoint_path("bindings.py")),
                "descriptions",
                "--app",
                PROBE_APP,
                "--json",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=120,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        cli_payload = json.loads(result.stdout)
        cli_description = next(
            item
            for item in cli_payload["descriptions"]
            if item["path"] == "probe_screen/probe_panel/probe_button"
        )
        self.assertEqual(cli_description["comments"], [BINDINGS_COMMENT])

    def test_objects_endpoint_matches_the_evidence_file(self) -> None:
        rt = self._record()
        harness = web_support.WebHarness(sessions_root=self.sessions_root)
        self.addCleanup(harness.close)
        rows = read_ndjson(rt.session_dir / "objects.ndjson")
        frame_no = rows[-1]["frame_no"]
        status, _, payload = harness.json(
            "GET",
            f"/api/sessions/{rt.session_dir.name}/objects?frame={frame_no}",
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload, rows[-1])


if __name__ == "__main__":
    unittest.main()
