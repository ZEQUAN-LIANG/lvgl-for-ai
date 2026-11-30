from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
from pathlib import Path
from typing import Any, Mapping

BINDINGS_SCHEMA = "lvgl-verify-loop-bindings-v1"
BINDINGS_FILE = "bindings.json"
SESSION_SNAPSHOT_FILE = "bindings.json"

APP_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}\Z")
PATH_SEGMENT = re.compile(r"^[^\s/\\]+$")
MAX_TEXT = 2000
MAX_COMMENTS = 200
MAX_ALIAS = 64

DOCUMENT_FIELDS = ("schema", "app", "business", "objects", "snapshot_of")
ENTRY_FIELDS = ("alias", "key", "bindings")
BINDING_FIELDS = ("event", "business", "effect", "comments")
COMMENT_FIELDS = ("text", "round", "author")
STATES = frozenset({"ok", "stale_anchor", "event_gone", "unbound"})


class BindingsError(ValueError):
    def __init__(
        self, message: str, *, code: str = "invalid_bindings"
    ) -> None:
        super().__init__(message)
        self.code = code


def default_dir() -> Path:
    import paths

    return paths.bindings_root_from_env()


def app_path(directory: str | Path, app: str) -> Path:
    return Path(directory) / f"{app}.json"


def empty_document(app: str) -> dict[str, Any]:
    return {
        "schema": BINDINGS_SCHEMA,
        "app": app,
        "business": "",
        "objects": {},
    }


def _require_app(app: Any, *, expected: str | None) -> str:
    if not isinstance(app, str) or APP_NAME_RE.fullmatch(app) is None:
        raise BindingsError(f"invalid app name: {app!r}")
    if expected is not None and app != expected:
        raise BindingsError(
            f"document is for app {app!r}, expected {expected!r}"
        )
    return app


def _validate_text(value: Any, label: str, *, limit: int = MAX_TEXT) -> str:
    if not isinstance(value, str):
        raise BindingsError(f"{label} must be a string")
    if len(value) > limit:
        raise BindingsError(f"{label} exceeds {limit} characters")
    return value


def _validate_path(path: Any) -> str:
    if not isinstance(path, str) or not path:
        raise BindingsError("object path must be a non-empty string")
    if (
        "\\" in path
        or "//" in path
        or path.startswith("/")
        or path.endswith("/")
    ):
        raise BindingsError(f"object path is malformed: {path!r}")
    for segment in path.split("/"):
        if PATH_SEGMENT.fullmatch(segment) is None:
            raise BindingsError(
                f"object path segment is malformed: {segment!r}"
            )
    return path


def _validate_comments(value: Any) -> list[dict[str, Any]]:
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > MAX_COMMENTS:
        raise BindingsError(f"comments must be a list of <= {MAX_COMMENTS}")
    comments = []
    for comment in value:
        if not isinstance(comment, Mapping):
            raise BindingsError("each comment must be an object")
        unknown = sorted(set(comment) - set(COMMENT_FIELDS))
        if unknown:
            raise BindingsError(
                "comment has unexpected field(s) " + ", ".join(unknown)
            )
        text = _validate_text(comment.get("text"), "comment.text")
        if not text.strip():
            raise BindingsError("comment.text must not be blank")
        round_number = comment.get("round", 1)
        if (
            not isinstance(round_number, int)
            or isinstance(round_number, bool)
            or round_number < 1
        ):
            raise BindingsError("comment.round must be a positive integer")
        author = comment.get("author", "user")
        if not isinstance(author, str) or not author:
            raise BindingsError("comment.author must be a non-empty string")
        comments.append(
            {"text": text, "round": round_number, "author": author}
        )
    return comments


def _validate_binding(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise BindingsError("each binding must be an object")
    unknown = sorted(set(value) - set(BINDING_FIELDS))
    if unknown:
        raise BindingsError(
            "binding has unexpected field(s) " + ", ".join(unknown)
        )
    event = value.get("event")
    if not isinstance(event, str) or not event.strip():
        raise BindingsError("binding.event must be a non-empty string")
    if len(event) > 64:
        raise BindingsError("binding.event is too long")
    return {
        "event": event.strip(),
        "business": _validate_text(value.get("business", ""), "business"),
        "effect": _validate_text(value.get("effect", ""), "effect"),
        "comments": _validate_comments(value.get("comments", [])),
    }


def _validate_entry(path: str, value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise BindingsError(f"object entry for {path!r} must be an object")
    unknown = sorted(set(value) - set(ENTRY_FIELDS))
    if unknown:
        raise BindingsError(
            f"object entry for {path!r} has unexpected field(s) "
            + ", ".join(unknown)
        )
    alias = value.get("alias", "")
    if alias is None:
        alias = ""
    alias = _validate_text(alias, f"{path}.alias", limit=MAX_ALIAS)
    key = value.get("key", False)
    if not isinstance(key, bool):
        raise BindingsError(f"{path}.key must be a boolean")
    bindings = value.get("bindings", [])
    if not isinstance(bindings, list):
        raise BindingsError(f"{path}.bindings must be a list")
    return {
        "alias": alias,
        "key": key,
        "bindings": [_validate_binding(item) for item in bindings],
    }


def normalize(document: Mapping[str, Any]) -> dict[str, Any]:
    objects = document.get("objects") or {}
    if not isinstance(objects, Mapping):
        raise BindingsError("objects must be an object")
    normalized: dict[str, Any] = {
        "schema": BINDINGS_SCHEMA,
        "app": document.get("app"),
        "business": document.get("business", ""),
        "objects": {},
    }
    for path in sorted(objects):
        normalized["objects"][path] = {
            "alias": (objects[path].get("alias") or ""),
            "key": bool(objects[path].get("key", False)),
            "bindings": [
                {
                    "event": item.get("event", ""),
                    "business": item.get("business", ""),
                    "effect": item.get("effect", ""),
                    "comments": list(item.get("comments") or []),
                }
                for item in objects[path].get("bindings", [])
            ],
        }
    return normalized


def validate(
    document: Any, *, app: str | None = None, allow_any_app: bool = False
) -> dict[str, Any]:
    if not isinstance(document, Mapping):
        raise BindingsError("bindings document must be an object")
    if document.get("schema", BINDINGS_SCHEMA) != BINDINGS_SCHEMA:
        raise BindingsError(
            f"schema must be {BINDINGS_SCHEMA!r}, "
            f"got {document.get('schema')!r}"
        )
    if allow_any_app:
        _require_app(document.get("app"), expected=None)
    else:
        _require_app(document.get("app"), expected=app)
    unknown = sorted(set(document) - set(DOCUMENT_FIELDS) - {"schema", "app"})
    if unknown:
        raise BindingsError(
            "document has unexpected field(s) " + ", ".join(unknown)
        )
    _validate_text(document.get("business", ""), "business")
    objects = document.get("objects")
    if not isinstance(objects, Mapping):
        raise BindingsError("objects must be an object")
    for path, entry in objects.items():
        _validate_path(path)
        _validate_entry(path, entry)
    return normalize(document)


def load(directory: str | Path, app: str) -> dict[str, Any]:
    _require_app(app, expected=None)
    path = app_path(directory, app)
    if not path.is_file():
        return empty_document(app)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BindingsError(
            f"cannot read {path}: {exc}", code="bindings_unreadable"
        ) from exc
    return validate(data, app=app)


def save(directory: str | Path, document: Any) -> dict[str, Any]:
    data = validate(document, app=document.get("app"), allow_any_app=True)
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    path = app_path(root, data["app"])
    tmp = path.with_name(
        f"{path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp"
    )
    try:
        tmp.write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        tmp.replace(path)
    except OSError as exc:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise BindingsError(str(exc), code="bindings_write_error") from exc
    return data


def comment(
    directory: str | Path,
    app: str,
    path: str,
    event: str,
    text: str,
    *,
    round_number: int = 1,
    author: str = "user",
) -> dict[str, Any]:
    _validate_path(path)
    if not isinstance(event, str) or not event.strip():
        raise BindingsError("event must be a non-empty string")
    _require_app(app, expected=None)
    document = load(directory, app)
    entry = document["objects"].setdefault(
        path, {"alias": "", "key": False, "bindings": []}
    )
    target = None
    for item in entry["bindings"]:
        if item["event"] == event:
            target = item
            break
    if target is None:
        target = {
            "event": event,
            "business": "",
            "effect": "",
            "comments": [],
        }
        entry["bindings"].append(target)
    target["comments"].append(
        {"text": text, "round": round_number, "author": author}
    )
    return save(directory, document)


def snapshot_session(
    session_dir: str | Path,
    *,
    bindings_dir: str | Path | None = None,
    app: str | None = None,
) -> dict[str, Any] | None:
    root = Path(bindings_dir) if bindings_dir is not None else default_dir()
    if app is None or APP_NAME_RE.fullmatch(app) is None:
        return None
    source = app_path(root, app)
    if not source.is_file():
        return None
    data = source.read_bytes()
    try:
        document = validate(json.loads(data.decode("utf-8")), app=app)
    except (UnicodeDecodeError, json.JSONDecodeError, BindingsError):
        return None
    target = Path(session_dir)
    payload = dict(document)
    payload["snapshot_of"] = str(source)
    payload["sha256"] = hashlib.sha256(data).hexdigest()
    (target / SESSION_SNAPSHOT_FILE).write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return payload


def read_snapshot(session_dir: str | Path) -> dict[str, Any] | None:
    path = Path(session_dir) / SESSION_SNAPSHOT_FILE
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def descriptions(document: Mapping[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for path in sorted(document.get("objects") or {}):
        entry = document["objects"][path]
        for binding in entry.get("bindings", []):
            if not any(
                (binding.get("business"), binding.get("effect"))
            ) and not binding.get("comments"):
                continue
            items.append(
                {
                    "path": path,
                    "event": binding.get("event"),
                    "business": binding.get("business", ""),
                    "effect": binding.get("effect", ""),
                    "comments": [
                        item.get("text", "")
                        for item in binding.get("comments", [])
                    ],
                }
            )
    return items


def diff(
    app_document: Mapping[str, Any] | None,
    session_document: Mapping[str, Any] | None,
) -> dict[str, Any]:
    if not app_document or not session_document:
        return {}
    app_objects = set(app_document.get("objects") or {})
    session_objects = set(session_document.get("objects") or {})
    report: dict[str, Any] = {}
    if app_document.get("business") != session_document.get("business"):
        report["business"] = {
            "app": app_document.get("business", ""),
            "session": session_document.get("business", ""),
        }
    if app_objects - session_objects:
        report["objects_only_in_app"] = sorted(app_objects - session_objects)
    if session_objects - app_objects:
        report["objects_only_in_session"] = sorted(
            session_objects - app_objects
        )
    changed = []
    for path in sorted(app_objects & session_objects):
        if app_document["objects"][path] != session_document["objects"][path]:
            changed.append(path)
    if changed:
        report["changed_objects"] = changed
    return report


def decorate(
    document: Mapping[str, Any],
    row: Mapping[str, Any] | None,
    *,
    symbols: Mapping[str, tuple[str | None, str | None]] | None = None,
) -> dict[str, Any]:
    from .objects import object_index

    index = object_index(dict(row)) if row else {}
    described: list[dict[str, Any]] = []
    unbound: list[dict[str, Any]] = []
    for path in sorted(document.get("objects") or {}):
        entry = document["objects"][path]
        object_entry = index.get(path)
        for binding in entry.get("bindings", []):
            state = "ok"
            actual = None
            if object_entry is None:
                state = "stale_anchor"
            else:
                match = next(
                    (
                        event
                        for event in object_entry.get("events", [])
                        if event.get("code_name") == binding.get("event")
                    ),
                    None,
                )
                if match is None:
                    state = "event_gone"
                else:
                    actual = {
                        "cb": match.get("cb"),
                        "file": None,
                        "internal": False,
                    }
                    resolved = None
                    if symbols is not None:
                        resolved = symbols.get(str(match.get("cb")))
                    if resolved is not None:
                        name, location = resolved
                        actual["cb"] = name or actual["cb"]
                        actual["file"] = location
                        actual["internal"] = bool(
                            name is not None
                            and _looks_internal(name, location)
                        )
            described.append(
                {
                    "path": path,
                    "event": binding.get("event"),
                    "business": binding.get("business", ""),
                    "effect": binding.get("effect", ""),
                    "comments": [
                        item.get("text", "")
                        for item in binding.get("comments", [])
                    ],
                    "state": state,
                    "actual": actual,
                }
            )
        if object_entry is not None:
            described_events = {
                item.get("event") for item in entry.get("bindings", [])
            }
            for event in object_entry.get("events", []):
                name = event.get("code_name")
                if not name or name in described_events:
                    continue
                unbound.append(
                    {
                        "path": path,
                        "event": name,
                        "cb": event.get("cb"),
                    }
                )
    return {"descriptions": described, "unbound": unbound}


def _looks_internal(name: str | None, location: str | None) -> bool:
    if location:
        return not _is_user_location(location)
    if name is None:
        return False
    return name.startswith(("lv_", "_lv_", "lvgl_"))


def _is_user_location(location: str) -> bool:
    normalized = location.replace("\\", "/")
    return "/user/" in normalized or normalized.startswith("user/")
