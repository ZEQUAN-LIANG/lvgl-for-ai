from __future__ import annotations

import hashlib
import os
import shutil
import struct
import subprocess
from pathlib import Path
from typing import Callable, Iterable, Mapping

ToolResolver = Callable[[str], str | None]
Runner = Callable[..., subprocess.CompletedProcess[str]]

IMAGE_BASE_OFFSET = 24
PE32_MAGIC = 0x10B
PE32_PLUS_MAGIC = 0x20B


def pe_image_base(path: str | Path) -> int | None:
    try:
        with Path(path).open("rb") as handle:
            header = handle.read(0x40)
            if len(header) < 0x40 or header[0:2] != b"MZ":
                return None
            offset = struct.unpack_from("<I", header, 0x3C)[0]
            handle.seek(offset)
            record = handle.read(4 + 20 + 8 + IMAGE_BASE_OFFSET)
    except (OSError, struct.error):
        return None
    if len(record) < 4 + 20 + 8 + IMAGE_BASE_OFFSET:
        return None
    if record[0:4] != b"PE\0\0":
        return None
    magic = struct.unpack_from("<H", record, 24)[0]
    if magic not in (PE32_MAGIC, PE32_PLUS_MAGIC):
        return None
    image_base = struct.unpack_from("<Q", record, 24 + IMAGE_BASE_OFFSET)[0]
    return image_base if image_base > 0 else None


def rebase(address: str, *, module_base: str, image_base: int) -> str:
    value = int(address, 16)
    if value == 0:
        return "0x0"
    runtime = int(module_base, 16) if module_base else 0
    if runtime == 0:
        return f"0x{value:x}"
    return (
        f"0x{value - image_base + runtime:x}"
        if value > image_base
        else (f"0x{value:x}")
    )


def default_tool(name: str) -> str | None:
    override = os.environ.get("LVGL_VERIFY_LOOP_GCC")
    if override:
        candidate = Path(override).with_name(
            f"{name}.exe" if os.name == "nt" else name
        )
        if candidate.is_file():
            return str(candidate)
    return shutil.which(name)


def default_runner(
    command: list[str], **kwargs
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        **kwargs,
    )


class ResolutionCache:
    def __init__(self) -> None:
        self._entries: dict[
            tuple[str, str], tuple[str | None, str | None] | None
        ] = {}

    def get(self, key: tuple[str, str]):
        return self._entries.get(key, _MISSING)

    def put(self, key: tuple[str, str], value) -> None:
        self._entries[key] = value


_MISSING = object()


def file_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def engine_metadata(
    engine_path: str | Path, *, module_base: str | None = None
) -> dict[str, str]:
    path = Path(engine_path)
    metadata = {
        "path": str(path),
        "sha256": file_sha256(path),
    }
    if module_base:
        metadata["module_base"] = module_base
    return metadata


def resolve(
    engine_path: str | Path,
    addresses: Iterable[str],
    *,
    module_base: str | None = None,
    tool_resolver: ToolResolver | None = None,
    runner: Runner | None = None,
    cache: ResolutionCache | None = None,
) -> dict[str, tuple[str | None, str | None] | None]:
    path = Path(engine_path)
    unique = sorted(
        {address for address in addresses if address and address != "0x0"}
    )
    if not unique:
        return {}
    image_base = pe_image_base(path)
    tool_resolve = tool_resolver or default_tool
    addr2line = tool_resolve("addr2line")
    if addr2line is None or image_base is None:
        return {}

    binary_key = file_sha256(path)
    resolved: dict[str, tuple[str | None, str | None] | None] = {}
    pending: list[str] = []
    for address in unique:
        key = (binary_key, address)
        if cache is not None:
            cached = cache.get(key)
            if cached is not _MISSING:
                resolved[address] = cached
                continue
        pending.append(address)
    if not pending:
        return resolved

    rebased = [
        rebase(
            address, module_base=module_base or "0x0", image_base=image_base
        )
        for address in pending
    ]
    run = runner or default_runner
    try:
        result = run([addr2line, "-f", "-C", "-e", str(path), *rebased])
    except (OSError, subprocess.SubprocessError):
        return resolved
    lines = (result.stdout or "").splitlines()
    for position, address in enumerate(pending):
        name = lines[position * 2].strip() if len(lines) > position * 2 else ""
        location = (
            lines[position * 2 + 1].strip()
            if len(lines) > position * 2 + 1
            else ""
        )
        name_value = name if name and name != "??" else None
        location_value = (
            location
            if location and location != "??:0" and ":0" not in location
            else None
        )
        value = (
            None
            if name_value is None and location_value is None
            else (name_value, location_value)
        )
        resolved[address] = value
        if cache is not None:
            cache.put((binary_key, address), value)
    return resolved


def is_internal(name: str | None, location: str | None) -> bool:
    if location:
        normalized = location.replace("\\", "/")
        return "/user/" not in normalized and not normalized.startswith(
            "user/"
        )
    if name is None:
        return False
    return name.startswith(("lv_", "_lv_", "lvgl_"))


def resolve_objects(
    engine_path: str | Path,
    rows: Iterable[Mapping[str, object]],
    *,
    module_base: str | None,
    tool_resolver: ToolResolver | None = None,
    runner: Runner | None = None,
    cache: ResolutionCache | None = None,
) -> dict[str, tuple[str | None, str | None] | None]:
    addresses: list[str] = []
    for row in rows:
        for item in row.get("objects", []) or []:
            if not isinstance(item, Mapping):
                continue
            for event in item.get("events", []) or []:
                if isinstance(event, Mapping) and isinstance(
                    event.get("cb"), str
                ):
                    addresses.append(event["cb"])
    return resolve(
        engine_path,
        addresses,
        module_base=module_base,
        tool_resolver=tool_resolver,
        runner=runner,
        cache=cache,
    )
