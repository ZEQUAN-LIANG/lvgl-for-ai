from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

OBJECTS_SCHEMA = "lvgl-verify-loop-objects-v1"
OBJECTS_FILE = "objects.ndjson"


def read_objects(path: str | Path) -> list[dict[str, Any]]:
    source = Path(path)
    if not source.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(
        source.read_text(encoding="utf-8", errors="replace").splitlines(), 1
    ):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"{source}:{line_number}: invalid JSON: {exc.msg}"
            ) from exc
        if not isinstance(row, dict):
            raise ValueError(f"{source}:{line_number}: expected an object")
        if row.get("schema") != OBJECTS_SCHEMA:
            raise ValueError(
                f"{source}:{line_number}: schema must be {OBJECTS_SCHEMA!r}, "
                f"got {row.get('schema')!r}"
            )
        items = row.get("objects")
        if not isinstance(items, list):
            raise ValueError(f"{source}:{line_number}: objects must be a list")
        rows.append(row)
    rows.sort(key=lambda row: row.get("frame_no", 0))
    return rows


def frame_of(
    rows: Iterable[dict[str, Any]], frame_no: int
) -> dict[str, Any] | None:
    for row in rows:
        if row.get("frame_no") == frame_no:
            return row
    return None


def object_index(row: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        item["path"]: item
        for item in row.get("objects", [])
        if isinstance(item, dict) and isinstance(item.get("path"), str)
    }


def _depth_table(row: dict[str, Any]) -> dict[int, int]:
    depth: dict[int, int] = {}
    for item in row.get("objects", []):
        index = item.get("i")
        parent = item.get("parent")
        if not isinstance(index, int) or isinstance(index, bool):
            continue
        if parent in depth:
            depth[index] = depth[parent] + 1
        else:
            depth[index] = 0
    return depth


def effective_visible(row: dict[str, Any], path: str) -> bool:
    objects = object_index(row)
    item = objects.get(path)
    if item is None:
        return False
    by_index = {entry["i"]: entry for entry in row.get("objects", [])}
    current = item
    while current is not None:
        if current.get("visible") is False:
            return False
        parent = current.get("parent")
        current = by_index.get(parent) if parent is not None else None
    return True


def hit_test(row: dict[str, Any], x: int, y: int) -> dict[str, Any] | None:
    objects = row.get("objects", [])
    if not objects:
        return None
    depth = _depth_table(row)
    candidates = []
    for item in objects:
        if item.get("visible") is False:
            continue
        rect = item.get("rect")
        if not isinstance(rect, list) or len(rect) != 4:
            continue
        left, top, width, height = rect
        if not (left <= x < left + width and top <= y < top + height):
            continue
        if not effective_visible(row, item["path"]):
            continue
        candidates.append(item)
    if not candidates:
        for item in objects:
            if item.get("parent") == -1:
                return item
        return objects[0]
    return min(
        candidates,
        key=lambda item: (
            -depth.get(item.get("i"), 0),
            item["rect"][2] * item["rect"][3],
        ),
    )


def breadcrumb(path: str) -> list[str]:
    if not path:
        return []
    return [segment for segment in path.split("/") if segment]
