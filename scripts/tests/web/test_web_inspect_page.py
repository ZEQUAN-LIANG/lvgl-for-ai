from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import paths
from scripts.tests import web_support
from scripts.tests.session_fixtures import make_session

NODE = shutil.which("node")


def page_model(html: str) -> dict:
    prefix = "const MODEL = "
    for line in html.splitlines():
        if line.startswith(prefix):
            return json.loads(line[len(prefix) :].rstrip(";"))
    raise AssertionError("the page must embed MODEL")


class InspectPageTest(unittest.TestCase):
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

    def _page(self, session: Path) -> str:
        harness = web_support.WebHarness(sessions_root=session.parent)
        self.addCleanup(harness.close)
        status, _headers, body = harness.request("GET", "/")
        self.assertEqual(status, 200)
        return body.decode("utf-8")

    def test_mode_switch_and_help_live_next_to_app_management(self) -> None:
        session = make_session(
            self.root / "sessions",
            name="20260102-030405-abcd",
            with_objects=True,
            with_bindings=True,
        )
        html = self._page(session)
        manage = html.index('id="app-manage"')
        draw_mode = html.index('data-mode-btn="draw"')
        event_mode = html.index('data-mode-btn="event"')
        help_button = html.index("data-help")
        self.assertLess(manage, draw_mode)
        self.assertLess(draw_mode, event_mode)
        self.assertLess(event_mode, help_button)
        self.assertIn("普通标注", html)
        self.assertIn("事件标注", html)

    def test_replay_starts_in_draw_mode_and_hides_object_ui(self) -> None:
        session = make_session(
            self.root / "sessions",
            name="20260102-030405-abcd",
            with_objects=True,
            with_bindings=True,
        )
        html = self._page(session)
        self.assertIn('data-mode="draw"', html)
        self.assertIn('id="object-layer"', html)
        self.assertIn('id="object-card"', html)
        self.assertIn('id="detail-drawer"', html)
        self.assertIn('id="help-modal"', html)

    def test_model_carries_display_objects_and_bindings(self) -> None:
        session = make_session(
            self.root / "sessions",
            name="20260102-030405-abcd",
            display={"width": 40, "height": 30},
            with_objects=True,
            with_bindings=True,
        )
        model = page_model(self._page(session))
        self.assertEqual(model["display"], {"width": 40, "height": 30})
        self.assertEqual(model["objectFrames"], [1])
        self.assertTrue(model["canEventMode"])
        self.assertEqual(model["bindings"]["app"], "coffee")
        self.assertEqual(
            model["objectsUrl"], "/api/sessions/20260102-030405-abcd/objects"
        )
        self.assertEqual(
            model["bindingsUrl"], "/api/sessions/20260102-030405-abcd/bindings"
        )
        self.assertNotIn("whiteboardsUrl", model)

    def test_page_keeps_one_style_one_script_one_dialog(self) -> None:
        session = make_session(
            self.root / "sessions",
            name="20260102-030405-abcd",
            with_objects=True,
            with_bindings=True,
        )
        harness = web_support.WebHarness(sessions_root=session.parent)
        self.addCleanup(harness.close)
        status, headers, body = harness.request("GET", "/")
        self.assertEqual(status, 200)
        html = body.decode("utf-8")
        self.assertEqual(html.count("<style>"), 1)
        self.assertEqual(html.count("<script>"), 1)
        self.assertEqual(html.count("<dialog"), 1)
        policy = headers.get("Content-Security-Policy", "")
        self.assertIn("script-src 'self' 'unsafe-inline'", policy)

    def test_css_hides_the_other_mode_layers(self) -> None:
        css = (
            paths.CONSOLE_ROOT / "web" / "templates" / "inspect.css"
        ).read_text(encoding="utf-8")
        self.assertIn('#replay[data-mode="draw"] .inspect-only', css)
        self.assertIn('#replay[data-mode="event"] #draw-layer', css)
        self.assertIn('#replay[data-mode="event"] .annotation-block', css)
        self.assertIn('#replay[data-mode="draw"] .timeline-block', css)

    def test_script_only_touches_pointer_and_dom_visibility(self) -> None:
        script = (
            paths.CONSOLE_ROOT / "web" / "templates" / "inspect.js"
        ).read_text(encoding="utf-8")
        self.assertIn("replay.dataset.mode = applied", script)
        self.assertIn("el.layer.hidden = applied", script)
        self.assertIn("logic.hitTest", script)
        self.assertNotIn("annotationsUrl", script)

    def test_sessions_without_frames_disable_both_modes(self) -> None:
        session = make_session(
            self.root / "sessions",
            name="20260103-000000-beef",
            with_frames=False,
            with_timeline=False,
            with_frame_diffs=False,
        )
        html = self._page(session)
        model = page_model(html)
        self.assertFalse(model["hasFrames"])
        self.assertFalse(model["canEventMode"])
        self.assertEqual(model["objectFrames"], [])


@unittest.skipIf(NODE is None, "node is not installed")
class NodeInspectLogicTest(unittest.TestCase):
    def _run(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [NODE, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            cwd=str(paths.REPO_ROOT),
        )

    def test_inline_script_parses(self) -> None:
        script = paths.CONSOLE_ROOT / "web" / "templates" / "page.html"
        text = script.read_text(encoding="utf-8")
        start = text.index("<script>") + len("<script>")
        end = text.index("</script>", start)
        body = (
            text[start:end]
            .replace("{{MODEL_JSON}}", "{}")
            .replace("{{LIVE_WIRE_JSON}}", "{}")
        )
        tmp = Path(self.id().replace(".", "_") + ".js")
        target = Path(tempfile.gettempdir()) / tmp
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
        self.addCleanup(lambda: target.unlink(missing_ok=True))
        result = self._run(["--check", str(target)])
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_hit_test_logic_matches_the_python_reference(self) -> None:
        result = subprocess.run(
            [NODE, "--test", "scripts/tests/web/js/inspect_logic.test.mjs"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
            cwd=str(paths.REPO_ROOT),
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
