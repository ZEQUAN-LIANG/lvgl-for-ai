from __future__ import annotations

import paths

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCANNER = paths.SCRIPTS_DIR / "scan_lvgl_layers.py"


def run_scanner(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", "-B", str(SCANNER), *args],
        cwd=str(paths.REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )


class ScanLvglLayersTest(unittest.TestCase):
    def test_neutral_values_are_not_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="scan-layers-") as raw:
            fixture = Path(raw) / "neutral.c"
            fixture.write_text(
                "void build(lv_obj_t * obj, int32_t scale)\n"
                "{\n"
                "    lv_obj_set_style_transform_scale_x(obj, 256, 0);\n"
                "    lv_obj_set_style_clip_corner(obj, false, 0);\n"
                "}\n",
                encoding="utf-8",
            )
            result = run_scanner(str(fixture))
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertNotIn("transform_scale_x", result.stdout)
        self.assertNotIn("clip_corner", result.stdout)
        self.assertTrue(result.stdout.endswith("scanned 1 files, 0 notices\n"))

    def test_off_neutral_values_are_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="scan-layers-") as raw:
            fixture = Path(raw) / "trigger.c"
            fixture.write_text(
                "void build(lv_obj_t * obj, int32_t scale)\n"
                "{\n"
                "    lv_obj_set_style_transform_scale_x(obj, scale, 0);\n"
                "    lv_obj_set_style_clip_corner(obj, true, 0);\n"
                "}\n",
                encoding="utf-8",
            )
            result = run_scanner(str(fixture))
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertIn(
            "trigger.c:3 lv_obj_set_style_transform_scale_x "
            "value=scale trigger=transform",
            result.stdout,
        )
        self.assertIn(
            "trigger.c:4 lv_obj_set_style_clip_corner "
            "value=true trigger=clip_corner",
            result.stdout,
        )
        self.assertTrue(result.stdout.endswith("scanned 1 files, 2 notices\n"))

    def test_merged_transform_scale_is_reported_but_not_its_axis_forms(self) -> None:
        with tempfile.TemporaryDirectory(prefix="scan-layers-") as raw:
            fixture = Path(raw) / "merged.c"
            fixture.write_text(
                "void build(lv_obj_t * obj, int32_t scale)\n"
                "{\n"
                "    lv_obj_set_style_transform_scale(obj, 256, 0);\n"
                "    lv_obj_set_style_transform_scale(obj, scale, 0);\n"
                "    lv_obj_set_style_transform_scale_x(obj, 256, 0);\n"
                "}\n",
                encoding="utf-8",
            )
            result = run_scanner(str(fixture))
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertNotIn("merged.c:3", result.stdout)
        self.assertIn(
            "merged.c:4 lv_obj_set_style_transform_scale "
            "value=scale trigger=transform",
            result.stdout,
        )
        self.assertNotIn("merged.c:5", result.stdout)
        self.assertTrue(result.stdout.endswith("scanned 1 files, 1 notices\n"))

    def test_ternary_expression_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="scan-layers-") as raw:
            fixture = Path(raw) / "ternary.c"
            fixture.write_text(
                "void build(lv_obj_t * obj, bool flag)\n"
                "{\n"
                "    lv_obj_set_style_opa_layered(obj, flag ? 128 : 255, 0);\n"
                "    lv_obj_set_style_opa_layered(obj, 255, 0);\n"
                "    lv_obj_set_style_opa_layered(obj, LV_OPA_COVER, 0);\n"
                "}\n",
                encoding="utf-8",
            )
            result = run_scanner(str(fixture))
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertIn(
            "ternary.c:3 lv_obj_set_style_opa_layered "
            "value=flag ? 128 : 255 trigger=opa_layered",
            result.stdout,
        )
        self.assertNotIn("ternary.c:4", result.stdout)
        self.assertNotIn("ternary.c:5", result.stdout)
        self.assertTrue(result.stdout.endswith("scanned 1 files, 1 notices\n"))

    def test_missing_path_returns_two(self) -> None:
        with tempfile.TemporaryDirectory(prefix="scan-layers-") as raw:
            missing = Path(raw) / "does-not-exist"
            result = run_scanner(str(missing))
        self.assertEqual(result.returncode, 2)
        self.assertIn("path not found", result.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
