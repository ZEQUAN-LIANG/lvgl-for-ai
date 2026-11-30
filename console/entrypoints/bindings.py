from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence

CONSOLE_ROOT = Path(__file__).resolve().parent.parent
if str(CONSOLE_ROOT) not in sys.path:
    sys.path.insert(0, str(CONSOLE_ROOT))

from control import bindings
from control import objects as objects_module
from control import symbols


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bindings.py",
        description=(
            "Read object/event bindings for an app: AI-facing descriptions, "
            "the full object index, comments and session diffs."
        ),
    )
    parser.add_argument(
        "command",
        choices=("descriptions", "list", "get", "comment", "diff"),
    )
    parser.add_argument("path", nargs="?", default=None)
    parser.add_argument("event", nargs="?", default=None)
    parser.add_argument("--app", required=True)
    parser.add_argument("--session", default=None)
    parser.add_argument("--text", default=None)
    parser.add_argument(
        "--text-file",
        type=Path,
        default=None,
        help=(
            "read the comment text from a UTF-8 file; prefer this over --text "
            "because python -I decodes Windows argv with the ANSI code page"
        ),
    )
    parser.add_argument("--round", type=int, default=None)
    parser.add_argument("--repo-root", type=Path, default=None)
    parser.add_argument("--json", action="store_true")
    return parser


def _emit(payload: Any, as_json: bool) -> None:
    if as_json:
        text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    else:
        text = json.dumps(payload, ensure_ascii=False, indent=2)
    _write_stdout(text)


def _write_stdout(text: str) -> None:
    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is None:
        print(text)
        return
    buffer.write((text + "\n").encode("utf-8"))
    buffer.flush()


def _comment_text(args: argparse.Namespace) -> str | None:
    if args.text_file is not None:
        return args.text_file.read_text(encoding="utf-8").strip()
    from_text = args.text
    if from_text is not None:
        return _repair_ansi_text(from_text)
    return None


def _repair_ansi_text(text: str) -> str:
    try:
        return text.encode("gbk").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text


def _session_row(session: str | None) -> dict[str, Any] | None:
    if session is None:
        return None
    root = Path(session)
    rows = objects_module.read_objects(root / objects_module.OBJECTS_FILE)
    return rows[-1] if rows else None


def _session_symbols(
    session: str | None, row: dict[str, Any] | None
) -> dict[str, Any] | None:
    if session is None or row is None:
        return None
    manifest_path = Path(session) / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    engine = manifest.get("engine")
    if not isinstance(engine, dict):
        return None
    engine_path = engine.get("path")
    if not isinstance(engine_path, str) or not Path(engine_path).is_file():
        return None
    try:
        return symbols.resolve_objects(
            engine_path, [row], module_base=engine.get("module_base")
        )
    except (OSError, ValueError):
        return None


def run(args: argparse.Namespace) -> dict[str, Any]:
    directory = (
        args.repo_root.expanduser().resolve() / "user" / "bindings"
        if args.repo_root is not None
        else bindings.default_dir()
    )
    if args.command == "comment":
        text = _comment_text(args)
        if not args.path or not args.event or not text:
            raise SystemExit(
                "comment needs <path> <event> --text ... | --text-file FILE"
            )
        document = bindings.comment(
            directory,
            args.app,
            args.path,
            args.event,
            text,
            round_number=args.round or 1,
        )
        return {"app": args.app, "objects": len(document["objects"])}

    document = bindings.load(directory, args.app)
    if args.command == "descriptions":
        return {
            "app": args.app,
            "descriptions": bindings.descriptions(document),
        }
    if args.command == "list":
        return {
            "app": args.app,
            "business": document["business"],
            "objects": {
                path: {"alias": entry["alias"], "key": entry["key"]}
                for path, entry in document["objects"].items()
            },
        }
    if args.command == "get":
        if not args.path:
            raise SystemExit("get needs <path>")
        entry = document["objects"].get(args.path)
        if entry is None:
            raise SystemExit(f"unknown object path: {args.path}")
        return {"app": args.app, "path": args.path, "entry": entry}

    session_document = (
        bindings.read_snapshot(args.session) if args.session else None
    )
    report = bindings.diff(document, session_document)
    if args.session:
        row = _session_row(args.session)
        decorated = bindings.decorate(
            document, row, symbols=_session_symbols(args.session, row)
        )
        report["descriptions"] = decorated["descriptions"]
        report["unbound"] = decorated["unbound"]
    return {"app": args.app, "diff": report}


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        payload = run(args)
    except (
        bindings.BindingsError,
        FileNotFoundError,
        ValueError,
        OSError,
    ) as exc:
        sys.stderr.write(f"[bindings] error: {exc}\n")
        return 1
    _emit(payload, args.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
