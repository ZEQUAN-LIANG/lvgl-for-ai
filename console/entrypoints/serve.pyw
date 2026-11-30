#!/usr/bin/env pythonw
"""Windows no-console launcher for the web viewer.

Double-click this file (or run ``pythonw -I core/web.pyw``) to start the
server without a console window, open the page in the default browser, and
stop the server when the last browser page closes. A bare launch (no flags,
as when ``LVGL-AI-Viewer.exe`` or a double-click starts it) reuses a viewer that is
already listening on the default address: the page is opened and this process
exits. Explicit flags keep the normal startup path. ``web.py`` remains the
console entry point for development and automation.
"""

from __future__ import annotations

import sys
from pathlib import Path

# ``python -I`` / ``pythonw -I`` does not add the script directory to sys.path.
RUNTIME_ROOT = Path(__file__).resolve().parent.parent
if str(RUNTIME_ROOT) not in sys.path:
    sys.path.insert(0, str(RUNTIME_ROOT))

from entrypoints.serve import main  # noqa: E402
from web import DEFAULT_HOST, DEFAULT_PORT, launcher  # noqa: E402
from web.urls import page_url  # noqa: E402

VIEWER_URL = page_url(DEFAULT_HOST, DEFAULT_PORT)


def _show_error(message: str) -> None:
    launcher.show_message(message, "LVGL AI Web")


def _run() -> int:
    try:
        if not sys.argv[1:]:
            if launcher.reuse_running_viewer():
                return 0
        code = main(["--open", "--exit-on-close", "--no-build", *sys.argv[1:]])
    except Exception as exc:  # noqa: BLE001 - no console to print to
        _show_error(
            f"网页端启动失败：{exc}\n"
            f"如果服务已在运行，请手动访问 {VIEWER_URL}"
        )
        return 1
    if code:
        _show_error(
            "网页端启动失败：端口可能被占用，或构建环境不可用。"
            f"请检查 {VIEWER_URL} 后重试。"
        )
    return code


if __name__ == "__main__":
    raise SystemExit(_run())
