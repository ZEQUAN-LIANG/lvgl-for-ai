from __future__ import annotations

import argparse
import os
import re
import sys

SKIP_DIRS = {
    ".git",
    "assets",
    "build",
    "dist",
    "engine",
    "lvgl",
    "node_modules",
    "release",
    "simulator",
    "third_part",
    "third_party",
    "__pycache__",
}
SOURCE_EXT = (".c", ".h")

NEUTRAL = {
    "transform_scale": ("256",),
    "transform_scale_x": ("256",),
    "transform_scale_y": ("256",),
    "transform_zoom": ("256",),
    "transform_rotation": ("0",),
    "transform_angle": ("0",),
    "transform_skew_x": ("0",),
    "transform_skew_y": ("0",),
    "opa_layered": ("255", "LV_OPA_COVER", "LV_OPA_100"),
    "blend_mode": ("LV_BLEND_MODE_NORMAL",),
    "bitmap_mask_src": ("NULL",),
    "clip_corner": ("false", "0"),
}
TRIGGER = {
    "transform_scale": "transform",
    "transform_scale_x": "transform",
    "transform_scale_y": "transform",
    "transform_zoom": "transform",
    "transform_rotation": "transform",
    "transform_angle": "transform",
    "transform_skew_x": "transform",
    "transform_skew_y": "transform",
    "opa_layered": "opa_layered",
    "blend_mode": "blend_mode",
    "bitmap_mask_src": "bitmap_mask",
    "clip_corner": "clip_corner",
}

SETTER_RE = re.compile(r"\b(lv_obj_set_style_|lv_style_set_)([a-z0-9_]+)\s*\(")


def strip_comments(text):
    out = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] != "\n":
                out.append(" ")
                i += 1
        elif ch == "/" and i + 1 < n and text[i + 1] == "*":
            out.append(" ")
            out.append(" ")
            i += 2
            while i < n:
                if text[i] == "*" and i + 1 < n and text[i + 1] == "/":
                    out.append(" ")
                    out.append(" ")
                    i += 2
                    break
                out.append("\n" if text[i] == "\n" else " ")
                i += 1
        elif ch == "\"" or ch == "'":
            quote = ch
            out.append(ch)
            i += 1
            while i < n:
                cur = text[i]
                out.append(cur)
                if cur == "\\" and i + 1 < n:
                    out.append(text[i + 1])
                    i += 2
                    continue
                i += 1
                if cur == quote:
                    break
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def split_arguments(text, offset):
    args = []
    current = []
    depth = 1
    quote = None
    index = offset
    while index < len(text):
        char = text[index]
        if quote:
            current.append(char)
            if char == "\\" and index + 1 < len(text):
                current.append(text[index + 1])
                index += 2
                continue
            if char == quote:
                quote = None
        elif char in "\"'":
            quote = char
            current.append(char)
        elif char == "(":
            depth += 1
            current.append(char)
        elif char == ")":
            depth -= 1
            if depth == 0:
                args.append("".join(current))
                return args
            current.append(char)
        elif char == "," and depth == 1:
            args.append("".join(current))
            current = []
        else:
            current.append(char)
        index += 1
    return None


def compact(value):
    return " ".join(value.split())


def scan_file(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        text = strip_comments(handle.read())
    notices = []
    for match in SETTER_RE.finditer(text):
        api = match.group(1) + match.group(2)
        name = match.group(2)
        if name not in NEUTRAL:
            continue
        args = split_arguments(text, match.end())
        if not args or len(args) < 2:
            continue
        value = compact(args[1])
        if value in NEUTRAL[name]:
            continue
        line = text.count("\n", 0, match.start()) + 1
        notices.append((line, api, name, value))
    return notices


def collect(paths):
    collected = []
    seen = set()
    for raw in paths:
        if not os.path.exists(raw):
            raise FileNotFoundError(raw)
        if os.path.isfile(raw):
            candidates = [(raw, raw)]
        else:
            candidates = []
            for root, dirs, files in os.walk(raw):
                dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
                for name in sorted(files):
                    full = os.path.join(root, name)
                    candidates.append((full, os.path.relpath(full, raw)))
        for full, shown in candidates:
            if not full.endswith(SOURCE_EXT):
                continue
            key = os.path.normcase(os.path.abspath(full))
            if key in seen:
                continue
            seen.add(key)
            collected.append((full, shown.replace(os.sep, "/")))
    return collected


def main(argv):
    parser = argparse.ArgumentParser(
        description="Report LVGL style setters that force an off-screen layer."
    )
    parser.add_argument(
        "paths",
        nargs="*",
        default=["user/app"],
        help="files or directories to scan (default: user/app)",
    )
    parser.add_argument(
        "--brief",
        action="store_true",
        help="print only file:line and API",
    )
    options = parser.parse_args(argv)

    try:
        files = collect(options.paths)
    except FileNotFoundError as error:
        sys.stderr.write("error: path not found: %s\n" % error)
        return 2

    rows = []
    for full, shown in files:
        for line, api, name, value in scan_file(full):
            rows.append((shown, line, api, name, value))
    rows.sort(key=lambda row: (row[0], row[1], row[2]))

    for shown, line, api, name, value in rows:
        if options.brief:
            print("%s:%d %s" % (shown, line, api))
        else:
            print(
                "%s:%d %s value=%s trigger=%s"
                % (shown, line, api, value, TRIGGER[name])
            )
    print("scanned %d files, %d notices" % (len(files), len(rows)))
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    sys.exit(main(sys.argv[1:]))
