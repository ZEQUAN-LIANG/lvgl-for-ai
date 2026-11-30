from __future__ import annotations

from typing import Any

LIVE_STATE_ATTRS = {
    "idle": "stopped",
    "starting": "starting",
    "running": "running",
    "stopping": "running",
}


def live_state_attr(state: Any) -> str:
    return LIVE_STATE_ATTRS.get(str(state or ""), "stopped")


def is_live_state(state: Any) -> bool:
    return live_state_attr(state) != "stopped"


def availability(
    *,
    live: bool,
    snapshot: bool,
    recorded: bool,
    has_frames: bool,
    can_event: bool,
) -> dict[str, bool]:
    draw = bool(not live and not snapshot and has_frames)
    event = bool(draw and recorded and can_event)
    return {"draw": draw, "event": event}
