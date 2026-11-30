from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from control import bindings as bindings_module
from scripts.tests import web_support
from scripts.tests.session_fixtures import make_session
from scripts.tests.web.test_web_live_session import Factory, SessionFakeRuntime
from web import mode_policy

MODE_KEYS = ("draw", "event")
CASES = [
    (False, False, True, True, True),
    (False, False, True, True, False),
    (False, False, True, False, True),
    (False, False, False, True, True),
    (False, True, True, True, True),
    (True, False, True, True, True),
    (True, False, False, True, True),
]
ALL_STATES = [
    (live, snapshot, recorded, has_frames, can_event)
    for live in (False, True)
    for snapshot in (False, True)
    for recorded in (False, True)
    for has_frames in (False, True)
    for can_event in (False, True)
]


def state_of(live, snapshot, recorded, has_frames, can_event) -> dict:
    return {
        "live": live,
        "snapshot": snapshot,
        "recorded": recorded,
        "has_frames": has_frames,
        "can_event": can_event,
    }


class ModePolicyTest(unittest.TestCase):
    def test_live_blocks_both_modes(self) -> None:
        for state in ALL_STATES:
            if not state[0]:
                continue
            result = mode_policy.availability(**state_of(*state))
            self.assertFalse(result["draw"], state)
            self.assertFalse(result["event"], state)

    def test_snapshot_blocks_both_modes(self) -> None:
        for state in ALL_STATES:
            if not state[1]:
                continue
            result = mode_policy.availability(**state_of(*state))
            self.assertFalse(result["draw"], state)
            self.assertFalse(result["event"], state)

    def test_event_mode_implies_draw_mode(self) -> None:
        for state in ALL_STATES:
            result = mode_policy.availability(**state_of(*state))
            if result["event"]:
                self.assertTrue(result["draw"], state)

    def test_event_mode_needs_a_recording_with_objects_and_frames(
        self,
    ) -> None:
        for state in ALL_STATES:
            result = mode_policy.availability(**state_of(*state))
            expected = bool(
                not state[0]
                and not state[1]
                and state[2]
                and state[3]
                and state[4]
            )
            self.assertEqual(result["event"], expected, state)

    def test_draw_mode_needs_frames_a_replay_and_no_snapshot(self) -> None:
        for state in ALL_STATES:
            result = mode_policy.availability(**state_of(*state))
            expected = bool(not state[0] and not state[1] and state[3])
            self.assertEqual(result["draw"], expected, state)

    def test_unrecorded_session_with_frames_can_draw_but_not_annotate_events(
        self,
    ) -> None:
        result = mode_policy.availability(
            **state_of(False, False, False, True, True)
        )
        self.assertTrue(result["draw"])
        self.assertFalse(result["event"])

    def test_mode_keys_are_stable(self) -> None:
        for state in CASES:
            result = mode_policy.availability(**state_of(*state))
            self.assertEqual(tuple(result), MODE_KEYS)

    def test_live_state_attribute_collapses_to_three_values(self) -> None:
        self.assertEqual(mode_policy.live_state_attr("idle"), "stopped")
        self.assertEqual(mode_policy.live_state_attr("starting"), "starting")
        self.assertEqual(mode_policy.live_state_attr("running"), "running")
        self.assertEqual(mode_policy.live_state_attr("stopping"), "running")
        self.assertEqual(mode_policy.live_state_attr(None), "stopped")
        self.assertEqual(mode_policy.live_state_attr("bogus"), "stopped")


class InspectModePageTest(unittest.TestCase):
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
        self.sessions = self.root / "sessions"

    def _page(self, session: Path, runner=None) -> str:
        harness = web_support.WebHarness(
            sessions_root=self.sessions,
            runtime_factory=runner,
        )
        self.addCleanup(harness.close)
        status, _, body = harness.request("GET", "/")
        self.assertEqual(status, 200)
        return body.decode("utf-8")

    def _model(self, html: str) -> dict:
        prefix = "const MODEL = "
        for line in html.splitlines():
            if line.startswith(prefix):
                return json.loads(line[len(prefix) :].rstrip(";"))
        raise AssertionError("the page must embed MODEL")

    def _replay_attrs(self, html: str) -> dict:
        marker = 'id="replay"'
        start = html.index(marker)
        end = html.index(">", start)
        attrs = {}
        for chunk in html[start:end].split():
            if "=" in chunk:
                key, value = chunk.split("=", 1)
                attrs[key] = value.strip('"')
        return attrs

    def test_recorded_session_reports_modes_as_available(self) -> None:
        session = make_session(
            self.sessions,
            name="20260102-030405-abcd",
            with_objects=True,
            with_bindings=True,
        )
        html = self._page(session)
        model = self._model(html)
        self.assertTrue(model["recorded"])
        self.assertTrue(model["hasFrames"])
        self.assertTrue(model["canEventMode"])
        attrs = self._replay_attrs(html)
        self.assertEqual(attrs["data-live-state"], "stopped")
        self.assertEqual(attrs["data-can-event"], "1")
        self.assertEqual(attrs["data-recorded"], "1")

    def test_session_without_objects_cannot_enter_event_mode(self) -> None:
        session = make_session(
            self.sessions,
            name="20260102-030405-abcd",
            with_objects=False,
        )
        model = self._model(self._page(session))
        self.assertTrue(model["recorded"])
        self.assertFalse(model["canEventMode"])

    def test_session_with_objects_but_no_recording_cannot_enter_event_mode(
        self,
    ) -> None:
        session = make_session(
            self.sessions,
            name="20260103-000000-beef",
            with_objects=True,
            with_timeline=False,
            with_frame_diffs=False,
        )
        model = self._model(self._page(session))
        self.assertFalse(model["recorded"])
        self.assertTrue(model["objectFrames"])
        self.assertFalse(model["canEventMode"])

    def test_session_without_frames_reports_no_frames(self) -> None:
        session = make_session(
            self.sessions,
            name="20260103-000000-beef",
            with_frames=False,
            with_timeline=False,
            with_frame_diffs=False,
        )
        html = self._page(session)
        model = self._model(html)
        self.assertFalse(model["hasFrames"])
        self.assertFalse(model["canEventMode"])
        self.assertEqual(self._replay_attrs(html)["data-has-frames"], "0")

    def test_page_renders_running_live_state(self) -> None:
        session = make_session(
            self.sessions,
            name="20260102-030405-abcd",
            with_objects=True,
        )
        runner = Factory(lambda index: SessionFakeRuntime(session))
        harness = web_support.WebHarness(
            sessions_root=self.sessions,
            runtime_factory=runner,
        )
        self.addCleanup(harness.close)
        self.addCleanup(lambda: harness.json("POST", "/api/live/stop"))
        status, _, payload = harness.json("POST", "/api/live/start")
        self.assertEqual(status, 200, payload)
        status, _, body = harness.request("GET", "/")
        self.assertEqual(status, 200)
        attrs = self._replay_attrs(body.decode("utf-8"))
        self.assertEqual(attrs["data-live-state"], "running")


class LiveWriteGuardTest(unittest.TestCase):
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
        self.sessions = self.root / "sessions"
        self.session = make_session(
            self.sessions,
            name="20260102-030405-abcd",
            with_objects=True,
        )
        self.runner = Factory(lambda index: SessionFakeRuntime(self.session))
        self.harness = web_support.WebHarness(
            sessions_root=self.sessions,
            runtime_factory=self.runner,
        )
        self.addCleanup(self.harness.close)
        self.addCleanup(self._stop_live)

    def _stop_live(self) -> None:
        try:
            self.harness.request("POST", "/api/live/stop")
        except OSError:
            pass

    def _start_live(self) -> None:
        status, _, payload = self.harness.json("POST", "/api/live/start")
        self.assertEqual(status, 200, payload)
        self.assertTrue(payload["running"])

    def _note(self) -> dict:
        return {
            "frame_no": 1,
            "t_ms": 0,
            "regions": [{"x": 0, "y": 0, "w": 2, "h": 2}],
            "tags": ["layout"],
            "text": "写守卫",
        }

    def _whiteboard(self) -> dict:
        return {
            "scope": {"kind": "global"},
            "text": "写守卫",
            "labels": [],
            "objects": {"version": "5.3.0", "objects": []},
            "confirmed": True,
        }

    def _binding(self) -> dict:
        return {
            "app": "coffee",
            "business": "",
            "objects": {
                "screen/btn": {
                    "alias": "",
                    "key": False,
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

    def _assert_refused(self, method: str, path: str, payload=None) -> None:
        status, _, body = self.harness.json(method, path, payload=payload)
        self.assertEqual(status, 409, body)
        self.assertEqual(body["error"]["code"], "live_active")

    def test_annotation_write_is_refused_while_live(self) -> None:
        self._start_live()
        self._assert_refused(
            "POST",
            f"/api/sessions/{self.session.name}/annotations",
            payload=self._note(),
        )
        self.assertFalse((self.session / "annotations.json").exists())

    def test_annotation_delete_is_refused_while_live(self) -> None:
        self._start_live()
        self._assert_refused(
            "DELETE",
            f"/api/sessions/{self.session.name}/annotations/n1",
        )

    def test_whiteboard_write_is_refused_while_live(self) -> None:
        self._start_live()
        self._assert_refused(
            "POST",
            f"/api/sessions/{self.session.name}/whiteboards",
            payload=self._whiteboard(),
        )

    def test_whiteboard_delete_is_refused_while_live(self) -> None:
        self._start_live()
        self._assert_refused(
            "DELETE",
            f"/api/sessions/{self.session.name}/whiteboards/w1",
        )

    def test_bindings_write_is_refused_while_live(self) -> None:
        self._start_live()
        self._assert_refused(
            "POST",
            f"/api/sessions/{self.session.name}/bindings",
            payload=self._binding(),
        )
        self.assertFalse((self.bindings_root / "coffee.json").is_file())

    def test_binding_comment_is_refused_while_live(self) -> None:
        self._start_live()
        self._assert_refused(
            "POST",
            f"/api/sessions/{self.session.name}/bindings/comment",
            payload={
                "app": "coffee",
                "path": "screen/btn",
                "event": "LV_EVENT_CLICKED",
                "text": "写守卫",
            },
        )

    def test_reads_still_work_while_live(self) -> None:
        self._start_live()
        for path in (
            f"/api/sessions/{self.session.name}/annotations",
            f"/api/sessions/{self.session.name}/bindings",
            f"/api/sessions/{self.session.name}/objects?frame=1",
            f"/api/sessions/{self.session.name}/whiteboards",
        ):
            status, _, payload = self.harness.json("GET", path)
            self.assertEqual(status, 200, path)
            self.assertNotIn("error", payload, path)

    def test_write_is_allowed_once_live_stops(self) -> None:
        self._start_live()
        status, _, payload = self.harness.json("POST", "/api/live/stop")
        self.assertEqual(status, 200, payload)
        status, _, payload = self.harness.json(
            "POST",
            f"/api/sessions/{self.session.name}/bindings/comment",
            payload={
                "app": "coffee",
                "path": "screen/btn",
                "event": "LV_EVENT_CLICKED",
                "text": "停止后写",
            },
        )
        self.assertEqual(status, 200, payload)
        stored = bindings_module.load(self.bindings_root, "coffee")
        comments = stored["objects"]["screen/btn"]["bindings"][0]["comments"]
        self.assertEqual(comments[-1]["text"], "停止后写")


if __name__ == "__main__":
    unittest.main()
