from __future__ import annotations

import os
import socket
import subprocess
import sys
import webbrowser

from .webapp import DEFAULT_HOST, DEFAULT_PORT
from .urls import page_url

CONNECT_TIMEOUT_S = 0.25


def port_is_open(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    timeout: float = CONNECT_TIMEOUT_S,
) -> bool:
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def _open_with_webbrowser(url: str) -> bool:
    try:
        return bool(webbrowser.open(url))
    except Exception:  # noqa: BLE001 - every opener is best effort
        return False


def _open_with_startfile(url: str) -> bool:
    startfile = getattr(os, "startfile", None)
    if startfile is None:
        return False
    try:
        startfile(url)
        return True
    except OSError:
        return False


def _open_with_shell(url: str) -> bool:
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        shell32.ShellExecuteW.restype = ctypes.c_void_p
        shell32.ShellExecuteW.argtypes = [
            wintypes.HWND,
            wintypes.LPCWSTR,
            wintypes.LPCWSTR,
            wintypes.LPCWSTR,
            wintypes.LPCWSTR,
            ctypes.c_int,
        ]
        result = shell32.ShellExecuteW(None, "open", url, None, None, 1)
        return int(result or 0) > 32
    except Exception:  # noqa: BLE001 - a missing shell is not fatal
        return False


def default_openers() -> tuple:
    return (_open_with_webbrowser, _open_with_startfile, _open_with_shell)


def open_page(url: str, openers: tuple | None = None) -> bool:
    for opener in default_openers() if openers is None else openers:
        try:
            if opener(url):
                return True
        except Exception:  # noqa: BLE001 - try the next opener
            continue
    return False


def _split_command(command: str) -> tuple[str, list[str]]:
    text = command.strip()
    if text.startswith('"'):
        end = text.find('"', 1)
        if end > 0:
            return text[1:end], text[end + 1 :].split()
    head, _, tail = text.partition(" ")
    return head, tail.split()


def _read_registry_value(
    key: str, name: str | None, *, root=None
) -> str | None:
    try:
        import winreg

        hive = winreg.HKEY_CURRENT_USER if root is None else root
        with winreg.OpenKey(hive, key) as handle:
            value, _kind = winreg.QueryValueEx(handle, name or "")
            return value if isinstance(value, str) else None
    except (ImportError, OSError):
        return None


def _browser_command(prog_id: str, read_value=None) -> str | None:
    keys = (
        rf"{prog_id}\shell\open\command",
        rf"Software\Classes\{prog_id}\shell\open\command",
    )
    if read_value is not None:
        for key in keys:
            command = read_value(key, None)
            if command:
                return command
        return None
    try:
        import winreg
    except ImportError:
        return None
    for key in keys:
        for root in (winreg.HKEY_CLASSES_ROOT, winreg.HKEY_CURRENT_USER):
            command = _read_registry_value(key, None, root=root)
            if command:
                return command
    return None


def default_browser_argv(url: str, *, read_value=None) -> list[str] | None:
    if sys.platform != "win32":
        return None
    reader = _read_registry_value if read_value is None else read_value
    prog_id = reader(
        r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice",
        "ProgId",
    )
    if not prog_id:
        return None
    command = _browser_command(prog_id, read_value)
    if not command:
        return None
    exe, args = _split_command(command)
    if not exe:
        return None
    resolved = [url if arg in ("%1", "%L", "%l") else arg for arg in args]
    if not any(arg in ("%1", "%L", "%l") for arg in args):
        resolved.append(url)
    return [exe, *resolved]


def spawn_browser(url: str, *, argv=None) -> bool:
    if sys.platform != "win32":
        return False
    commands = []
    browser = argv if argv is not None else default_browser_argv(url)
    if browser:
        commands.append(browser)
    commands.append(["cmd", "/c", "start", "", url])
    for command in commands:
        try:
            subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                close_fds=True,
            )
            return True
        except OSError:
            continue
    return False


def show_message(message: str, title: str = "LVGL AI Viewer") -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, title, 0x40)
    except Exception:  # noqa: BLE001 - a missing message box is not fatal
        pass


def reuse_running_viewer(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    timeout: float = CONNECT_TIMEOUT_S,
    *,
    openers: tuple | None = None,
    spawner=None,
) -> bool:
    if not port_is_open(host, port, timeout):
        return False
    url = page_url(host, port)
    if open_page(url, openers):
        return True
    spawn = spawn_browser if spawner is None else spawner
    if spawn(url):
        return True
    raise OSError("could not open the browser")
