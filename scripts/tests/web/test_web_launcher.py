from __future__ import annotations

import paths

import importlib.util
import socket
import sys
import tempfile
import unittest
from unittest import mock

CONSOLE_ROOT = paths.CONSOLE_ROOT
PYW_LAUNCHER = paths.entrypoint_path("serve.pyw")

from web import DEFAULT_HOST, DEFAULT_PORT, create_server
from web import launcher
from web.urls import page_url


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((DEFAULT_HOST, 0))
        return int(sock.getsockname()[1])


def _listening_socket() -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind((DEFAULT_HOST, 0))
    sock.listen(1)
    return sock


def _load_web_pyw():
    spec = importlib.util.spec_from_file_location(
        "test_web_pyw_launcher", PYW_LAUNCHER
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {PYW_LAUNCHER}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PageUrlTest(unittest.TestCase):
    def test_default_page_url_is_the_documented_address(self) -> None:
        self.assertEqual(
            page_url(DEFAULT_HOST, DEFAULT_PORT), "http://127.0.0.1:8765/"
        )

    def test_page_url_accepts_a_bound_ephemeral_port(self) -> None:
        self.assertEqual(
            page_url(DEFAULT_HOST, 8766), "http://127.0.0.1:8766/"
        )


class PortProbeTest(unittest.TestCase):
    def test_a_listening_socket_is_detected(self) -> None:
        sock = _listening_socket()
        self.addCleanup(sock.close)
        port = int(sock.getsockname()[1])
        self.assertTrue(launcher.port_is_open(DEFAULT_HOST, port))

    def test_a_closed_port_is_not_detected(self) -> None:
        port = _free_port()
        self.assertFalse(launcher.port_is_open(DEFAULT_HOST, port))

    def test_the_real_web_server_is_detected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            server = create_server(
                sessions_root=tmp, host=DEFAULT_HOST, port=0
            )
            self.addCleanup(server.server_close)
            port = int(server.server_address[1])
            self.assertTrue(launcher.port_is_open(DEFAULT_HOST, port))


class BrowserCommandTest(unittest.TestCase):
    def test_the_user_choice_command_gets_the_url_into_the_placeholder(
        self,
    ) -> None:
        values = {
            (
                r"Software\Microsoft\Windows\Shell\Associations"
                r"\UrlAssociations\http\UserChoice",
                "ProgId",
            ): "ChromeHTML",
            (r"ChromeHTML\shell\open\command", None): (
                '"C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe" '
                "--single-argument %1"
            ),
        }

        def read(key, name, **_kwargs):
            return values.get((key, name))

        argv = launcher.default_browser_argv(
            "http://127.0.0.1:8765/", read_value=read
        )
        self.assertEqual(
            argv,
            [
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                "--single-argument",
                "http://127.0.0.1:8765/",
            ],
        )

    def test_a_command_without_a_placeholder_still_gets_the_url(self) -> None:
        values = {
            (
                r"Software\Microsoft\Windows\Shell\Associations"
                r"\UrlAssociations\http\UserChoice",
                "ProgId",
            ): "FirefoxHTML",
            (r"FirefoxHTML\shell\open\command", None): (
                r'"C:\Program Files\Mozilla Firefox\firefox.exe" -osint -url'
            ),
        }

        def read(key, name, **_kwargs):
            return values.get((key, name))

        self.assertEqual(
            launcher.default_browser_argv("http://x/", read_value=read),
            [
                r"C:\Program Files\Mozilla Firefox\firefox.exe",
                "-osint",
                "-url",
                "http://x/",
            ],
        )

    def test_an_unknown_prog_id_falls_back_to_the_shell(self) -> None:
        self.assertIsNone(
            launcher.default_browser_argv(
                "http://x/", read_value=lambda key, name, **kw: None
            )
        )

    def test_spawn_browser_tries_the_browser_then_cmd_start(self) -> None:
        spawned = []

        def fake_popen(command, **_kwargs):
            spawned.append(command)
            if len(spawned) == 1:
                raise OSError("no browser")
            return mock.Mock()

        with (
            mock.patch.object(
                launcher, "default_browser_argv", return_value=["browser", "x"]
            ),
            mock.patch.object(launcher.subprocess, "Popen", fake_popen),
        ):
            self.assertTrue(launcher.spawn_browser("http://x/"))
        self.assertEqual(
            spawned,
            [["browser", "x"], ["cmd", "/c", "start", "", "http://x/"]],
        )


class ReuseRunningViewerTest(unittest.TestCase):
    def test_a_running_viewer_is_reused_by_opening_its_page(self) -> None:
        calls = []

        def opener(url):
            calls.append(url)
            return True

        with mock.patch.object(launcher, "port_is_open", return_value=True):
            self.assertTrue(launcher.reuse_running_viewer(openers=(opener,)))
        self.assertEqual(calls, ["http://127.0.0.1:8765/"])

    def test_a_closed_port_reports_a_cold_start_without_opening(self) -> None:
        calls = []

        def opener(url):
            calls.append(url)
            return True

        with mock.patch.object(launcher, "port_is_open", return_value=False):
            self.assertFalse(launcher.reuse_running_viewer(openers=(opener,)))
        self.assertEqual(calls, [])

    def test_every_opener_failing_falls_back_to_spawning_the_browser(
        self,
    ) -> None:
        def broken(url):
            raise OSError("no browser")

        def unavailable(url):
            return False

        with (
            mock.patch.object(launcher, "port_is_open", return_value=True),
            mock.patch.object(
                launcher, "spawn_browser", return_value=True
            ) as spawn,
        ):
            self.assertTrue(
                launcher.reuse_running_viewer(
                    openers=(broken, unavailable),
                    spawner=lambda url: spawn(url),
                )
            )
        spawn.assert_called_once_with("http://127.0.0.1:8765/")

    def test_a_browser_that_cannot_be_opened_is_reported(self) -> None:
        with (
            mock.patch.object(launcher, "port_is_open", return_value=True),
            mock.patch.object(launcher.webbrowser, "open", return_value=False),
            mock.patch.object(
                launcher, "_open_with_startfile", return_value=False
            ),
            mock.patch.object(
                launcher, "_open_with_shell", return_value=False
            ),
            mock.patch.object(launcher, "spawn_browser", return_value=False),
        ):
            with self.assertRaises(OSError):
                launcher.reuse_running_viewer()

    def test_open_page_stops_at_the_first_opener_that_works(self) -> None:
        order = []

        def first(url):
            order.append("first")
            return False

        def second(url):
            order.append("second")
            return True

        def third(url):
            order.append("third")
            return True

        self.assertTrue(
            launcher.open_page(
                "http://127.0.0.1:8765/", (first, second, third)
            )
        )
        self.assertEqual(order, ["first", "second"])


class WebPywDecisionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.module = _load_web_pyw()

    def test_a_running_viewer_is_reused_without_starting_the_server(
        self,
    ) -> None:
        with (
            mock.patch.object(sys, "argv", [str(PYW_LAUNCHER)]),
            mock.patch.object(
                self.module.launcher,
                "reuse_running_viewer",
                return_value=True,
            ) as reuse,
            mock.patch.object(self.module, "main") as start_server,
        ):
            self.assertEqual(self.module._run(), 0)
        reuse.assert_called_once_with()
        start_server.assert_not_called()

    def test_a_cold_start_runs_the_server_which_opens_the_page(self) -> None:
        with (
            mock.patch.object(sys, "argv", [str(PYW_LAUNCHER)]),
            mock.patch.object(
                self.module.launcher,
                "reuse_running_viewer",
                return_value=False,
            ),
            mock.patch.object(
                self.module, "main", return_value=0
            ) as start_server,
        ):
            self.assertEqual(self.module._run(), 0)
        start_server.assert_called_once_with(
            ["--open", "--exit-on-close", "--no-build"]
        )

    def test_a_browser_error_shows_the_launcher_error(self) -> None:
        with (
            mock.patch.object(sys, "argv", [str(PYW_LAUNCHER)]),
            mock.patch.object(
                self.module.launcher,
                "reuse_running_viewer",
                side_effect=OSError("no browser"),
            ),
            mock.patch.object(self.module, "main") as start_server,
            mock.patch.object(self.module, "_show_error") as show_error,
        ):
            self.assertEqual(self.module._run(), 1)
        start_server.assert_not_called()
        show_error.assert_called_once()
        self.assertIn("网页端启动失败", show_error.call_args.args[0])
        self.assertIn("http://127.0.0.1:8765/", show_error.call_args.args[0])

    def test_explicit_flags_keep_the_existing_startup_path(self) -> None:
        for flags in (
            ["--app", "coffee"],
            ["--manage"],
            ["--open"],
            ["--exit-on-close"],
            ["--port", "0"],
        ):
            with self.subTest(flags=flags):
                with (
                    mock.patch.object(
                        sys, "argv", [str(PYW_LAUNCHER), *flags]
                    ),
                    mock.patch.object(
                        self.module.launcher, "reuse_running_viewer"
                    ) as reuse,
                    mock.patch.object(
                        self.module, "main", return_value=0
                    ) as start_server,
                ):
                    self.assertEqual(self.module._run(), 0)
                reuse.assert_not_called()
                start_server.assert_called_once_with(
                    ["--open", "--exit-on-close", "--no-build", *flags]
                )


if __name__ == "__main__":
    unittest.main()
