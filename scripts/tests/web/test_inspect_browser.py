from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts.tests import web_support
from scripts.tests.session_fixtures import make_session
from scripts.tests.web.test_web_live_session import Factory, SessionFakeRuntime

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


def _launch(chromium):
    try:
        return chromium.launch(channel="chrome", headless=True)
    except Exception:
        return chromium.launch(headless=True)


class BrowserModesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if sync_playwright is None:
            raise unittest.SkipTest("playwright is not installed")
        cls._pw = sync_playwright().start()
        try:
            cls._browser = _launch(cls._pw.chromium)
        except Exception as exc:
            cls._pw.stop()
            raise unittest.SkipTest(f"no chromium available: {exc}") from exc

    @classmethod
    def tearDownClass(cls) -> None:
        if hasattr(cls, "_browser"):
            cls._browser.close()
        if hasattr(cls, "_pw"):
            cls._pw.stop()

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.sessions = self.root / "sessions"
        self.page = self._browser.new_page()
        self.addCleanup(self.page.close)

    def _open(self, runner=None) -> web_support.WebHarness:
        harness = web_support.WebHarness(
            sessions_root=self.sessions,
            runtime_factory=runner,
        )
        self.addCleanup(harness.close)
        return harness

    def _goto(self, harness: web_support.WebHarness, path: str = "/") -> None:
        self.page.goto(harness.base_url + path, wait_until="domcontentloaded")

    def _modes(self) -> dict:
        return self.page.evaluate(
            """() => {
              const buttons = Array.from(
                document.querySelectorAll("[data-mode-btn]")
              );
              const replay = document.getElementById("replay");
              return {
                mode: replay.dataset.mode,
                disabled: Object.fromEntries(
                  buttons.map((b) => [b.dataset.modeBtn, b.disabled])
                ),
                opacity: buttons.map(
                  (b) => getComputedStyle(b).opacity
                )
              };
            }"""
        )

    def _tab(self) -> None:
        self.page.keyboard.press("Tab")
        self.page.wait_for_timeout(120)

    def _last_frame(self) -> None:
        self.page.wait_for_function(
            """() => {
              const hud = document.getElementById("hud-frame-no");
              return hud && hud.textContent.trim() !== "----";
            }"""
        )

    def test_recorded_session_allows_event_mode_and_tab(self) -> None:
        session = make_session(self.sessions, with_objects=True)
        harness = self._open()
        self._goto(harness, f"/?session={session.name}")
        self._last_frame()
        modes = self._modes()
        self.assertEqual(modes["disabled"], {"draw": False, "event": False})
        self._tab()
        self.assertEqual(self._modes()["mode"], "event")
        self._tab()
        self.assertEqual(self._modes()["mode"], "draw")

    def test_session_without_objects_greys_event_mode(self) -> None:
        session = make_session(self.sessions, with_objects=False)
        harness = self._open()
        self._goto(harness, f"/?session={session.name}")
        self._last_frame()
        modes = self._modes()
        self.assertFalse(modes["disabled"]["draw"])
        self.assertTrue(modes["disabled"]["event"])
        self._tab()
        self.assertEqual(self._modes()["mode"], "draw")

    def test_session_without_a_recording_greys_event_mode(self) -> None:
        session = make_session(
            self.sessions,
            name="20260103-000000-beef",
            with_objects=True,
            with_timeline=False,
            with_frame_diffs=False,
        )
        harness = self._open()
        self._goto(harness, f"/?session={session.name}")
        modes = self._modes()
        self.assertFalse(modes["disabled"]["draw"])
        self.assertTrue(modes["disabled"]["event"])
        self._tab()
        self.assertEqual(self._modes()["mode"], "draw")

    def test_snapshot_view_greys_both_modes(self) -> None:
        session = make_session(
            self.sessions, with_objects=True, with_snapshot=True
        )
        harness = self._open()
        self._goto(harness, f"/?session={session.name}")
        self._last_frame()
        self.page.locator("button.snapshot").first.click()
        self.page.wait_for_function(
            """() => document.getElementById("hud-label").textContent.trim() === "SNAPSHOT" """
        )
        modes = self._modes()
        self.assertTrue(modes["disabled"]["draw"])
        self.assertTrue(modes["disabled"]["event"])
        self._tab()
        self.assertEqual(self._modes()["mode"], "draw")

    def test_live_test_greys_both_modes_and_tab_does_nothing(self) -> None:
        session = make_session(self.sessions, with_objects=True)
        runner = Factory(lambda index: SessionFakeRuntime(session))
        harness = self._open(runner)
        self.addCleanup(lambda: harness.request("POST", "/api/live/stop"))
        status, _, payload = harness.json("POST", "/api/live/start?mode=test")
        self.assertEqual(status, 200, payload)
        self._goto(harness, f"/?session={session.name}")
        self.page.wait_for_function(
            """() => document.getElementById("replay").dataset.liveState === "running" """
        )
        modes = self._modes()
        self.assertTrue(modes["disabled"]["draw"])
        self.assertTrue(modes["disabled"]["event"])
        self.assertEqual(modes["mode"], "draw")
        self._tab()
        self.assertEqual(self._modes()["mode"], "draw")
        box = self.page.locator("#object-layer")
        self.assertFalse(box.is_visible())
        status, _, body = harness.json(
            "POST",
            f"/api/sessions/{session.name}/annotations",
            payload={
                "frame_no": 1,
                "t_ms": 0,
                "regions": [{"x": 0, "y": 0, "w": 1, "h": 1}],
                "tags": [],
                "text": "浏览器写守卫",
            },
        )
        self.assertEqual(status, 409, body)
        self.assertEqual(body["error"]["code"], "live_active")

    def test_modes_come_back_after_live_stops(self) -> None:
        session = make_session(self.sessions, with_objects=True)
        runner = Factory(lambda index: SessionFakeRuntime(session))
        harness = self._open(runner)
        status, _, payload = harness.json("POST", "/api/live/start?mode=test")
        self.assertEqual(status, 200, payload)
        self._goto(harness, f"/?session={session.name}")
        self.page.wait_for_function(
            """() => document.getElementById("replay").dataset.liveState === "running" """
        )
        status, _, payload = harness.json("POST", "/api/live/stop")
        self.assertEqual(status, 200, payload)
        self.page.wait_for_function(
            """() => document.getElementById("replay").dataset.liveState === "stopped" """,
            timeout=10000,
        )
        modes = self._modes()
        self.assertFalse(modes["disabled"]["draw"])
        self.assertFalse(modes["disabled"]["event"])
        self._tab()
        self.assertEqual(self._modes()["mode"], "event")


if __name__ == "__main__":
    unittest.main()
