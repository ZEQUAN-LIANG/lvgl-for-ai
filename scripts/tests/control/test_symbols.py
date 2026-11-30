from __future__ import annotations

import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from control import symbols


def fake_pe(image_base: int = 0x400000) -> bytes:
    dos = bytearray(0x40)
    dos[0:2] = b"MZ"
    struct.pack_into("<I", dos, 0x3C, 0x40)
    coff_size = 20
    optional = bytearray(240)
    struct.pack_into("<H", optional, 0, 0x20B)
    struct.pack_into("<Q", optional, 24, image_base)
    header = bytearray(4)
    header[0:4] = b"PE\0\0"
    struct.pack_into("<H", header, 4 - 4 + 4, 0) if False else None
    coff = bytearray(coff_size)
    section = bytearray(40)
    return (
        bytes(dos)
        + bytes(header)
        + bytes(coff)
        + bytes(optional)
        + bytes(section)
    )


class PeImageBaseTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def _write(self, data: bytes, name: str = "fake.exe") -> Path:
        path = self.root / name
        path.write_bytes(data)
        return path

    def test_reads_the_pe_image_base(self) -> None:
        path = self._write(fake_pe(0x400000))
        self.assertEqual(symbols.pe_image_base(path), 0x400000)

    def test_reads_a_relocated_image_base(self) -> None:
        path = self._write(fake_pe(0x140000000))
        self.assertEqual(symbols.pe_image_base(path), 0x140000000)

    def test_garbage_input_returns_none(self) -> None:
        self.assertIsNone(symbols.pe_image_base(self._write(b"not a pe file")))
        self.assertIsNone(symbols.pe_image_base(self.root / "missing.exe"))


class ResolveTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.engine = self.root / "engine.exe"
        self.engine.write_bytes(fake_pe(0x400000))

    def test_addresses_are_rebased_with_the_module_base(self) -> None:
        self.assertEqual(
            symbols.rebase(
                "0x401000", module_base="0x400000", image_base=0x400000
            ),
            "0x401000",
        )
        self.assertEqual(
            symbols.rebase(
                "0x40b177", module_base="0x140000000", image_base=0x400000
            ),
            "0x14000b177",
        )
        self.assertEqual(
            symbols.rebase("0x0", module_base="0x400000", image_base=0x400000),
            "0x0",
        )

    def test_batch_resolution_uses_one_tool_call(self) -> None:
        calls: list[list[str]] = []

        def fake_run(command, **kwargs):
            calls.append(command)
            return subprocess.CompletedProcess(
                command,
                0,
                stdout="probe_click_cb\nC:/repo/user/app/x.c:42\n"
                "lv_obj_destructor\n??:0\n",
                stderr="",
            )

        resolved = symbols.resolve(
            self.engine,
            ["0x401000", "0x402000"],
            module_base="0x400000",
            tool_resolver=lambda name: "addr2line",
            runner=fake_run,
        )
        self.assertEqual(len(calls), 1)
        self.assertEqual(
            resolved["0x401000"], ("probe_click_cb", "C:/repo/user/app/x.c:42")
        )
        self.assertEqual(resolved["0x402000"], ("lv_obj_destructor", None))

    def test_missing_tool_degrades_to_addresses(self) -> None:
        resolved = symbols.resolve(
            self.engine,
            ["0x401000"],
            module_base="0x400000",
            tool_resolver=lambda name: None,
        )
        self.assertEqual(resolved, {})

    def test_unknown_address_is_reported_without_failure(self) -> None:
        def fake_run(command, **kwargs):
            return subprocess.CompletedProcess(
                command, 0, stdout="??\n??:0\n", stderr=""
            )

        resolved = symbols.resolve(
            self.engine,
            ["0x401000"],
            module_base="0x400000",
            tool_resolver=lambda name: "addr2line",
            runner=fake_run,
        )
        self.assertIsNone(resolved["0x401000"])

    def test_internal_callbacks_are_flagged(self) -> None:
        self.assertTrue(symbols.is_internal("lv_obj_destructor", None))
        self.assertTrue(symbols.is_internal("x", "engine/core/session.c:42"))
        self.assertFalse(
            symbols.is_internal("probe_click_cb", "user/app/x.c:42")
        )
        self.assertFalse(
            symbols.is_internal(
                "probe_click_cb",
                "C:/work/lvgl-for-ai/user/app/x.c:42",
            )
        )
        self.assertFalse(symbols.is_internal("probe_click_cb", None))

    def test_cache_avoids_repeating_the_tool_call(self) -> None:
        calls = []

        def fake_run(command, **kwargs):
            calls.append(command)
            return subprocess.CompletedProcess(
                command, 0, stdout="fn\nuser/app/x.c:1\n", stderr=""
            )

        cache = symbols.ResolutionCache()

        def resolver(name):
            return "addr2line"

        first = symbols.resolve(
            self.engine,
            ["0x401000"],
            module_base="0x400000",
            tool_resolver=resolver,
            runner=fake_run,
            cache=cache,
        )
        second = symbols.resolve(
            self.engine,
            ["0x401000"],
            module_base="0x400000",
            tool_resolver=resolver,
            runner=fake_run,
            cache=cache,
        )
        self.assertEqual(first, second)
        self.assertEqual(len(calls), 1)

    def test_symbols_reports_the_engine_metadata(self) -> None:
        metadata = symbols.engine_metadata(self.engine, module_base="0x400000")
        self.assertEqual(metadata["path"], str(self.engine))
        self.assertEqual(metadata["module_base"], "0x400000")
        self.assertRegex(metadata["sha256"], r"^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
