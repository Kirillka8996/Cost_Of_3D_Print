"""Тесты упаковки: спецификация PyInstaller, скрипт сборки и AppDir."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import build_appimage  # noqa: E402

SPEC = ROOT / "packaging" / "cost-of-print.spec"
BUILD_SCRIPT = ROOT / "tools" / "build.py"
README = ROOT / "README.md"


class PackagingTests(unittest.TestCase):
    def test_spec_bundles_entrypoint_and_assets(self):
        text = SPEC.read_text(encoding="utf-8")
        self.assertIn("main.py", text)
        self.assertIn("costcalc", text)
        self.assertIn("assets", text)
        self.assertIn("CostOfPrint", text)
        self.assertIn("console=False", text)

    def test_build_script_help(self):
        result = subprocess.run(
            [sys.executable, str(BUILD_SCRIPT), "--help"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--onefile", result.stdout)
        self.assertIn("--appimage", result.stdout)

    def test_appdir_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            binary = root / "bundle"
            binary.mkdir()
            (binary / "CostOfPrint").write_text("#!/bin/sh\n", encoding="utf-8")
            icon = root / "icon.png"
            icon.write_bytes(b"png")

            appdir = root / "AppDir"
            apprun = build_appimage.prepare_appdir(binary, appdir, icon)

            self.assertTrue(apprun.exists())
            self.assertTrue(os.access(apprun, os.X_OK))
            self.assertTrue((appdir / "usr" / "bin" / "CostOfPrint").exists())

            desktop = (appdir / "cost-of-print.desktop").read_text(encoding="utf-8")
            self.assertIn("Exec=CostOfPrint", desktop)
            self.assertIn("Categories=Utility;", desktop)
            self.assertIn("StartupWMClass=cost-of-print", desktop)

            icon_path = (
                appdir
                / "usr"
                / "share"
                / "icons"
                / "hicolor"
                / "256x256"
                / "apps"
                / "cost-of-print.png"
            )
            self.assertTrue(icon_path.exists())

    def test_readme_documents_build(self):
        text = README.read_text(encoding="utf-8")
        self.assertIn("Сборка приложения", text)
        self.assertIn("tools/build.py", text)
        self.assertIn("requirements-dev.txt", text)


if __name__ == "__main__":
    unittest.main()
