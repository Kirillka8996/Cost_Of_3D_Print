"""Тесты установки ярлыка и иконок в Linux."""

from __future__ import annotations

import configparser
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import install_linux  # noqa: E402

DESKTOP_TEMPLATE = ROOT / "packaging" / "cost-of-print.desktop"
APP_ID = install_linux.APP_ID


class DesktopEntryTests(unittest.TestCase):
    def test_template_is_valid_desktop_entry(self):
        text = DESKTOP_TEMPLATE.read_text(encoding="utf-8")
        parser = configparser.ConfigParser(interpolation=None, strict=False)
        parser.optionxform = str
        parser.read_string(text)

        self.assertTrue(parser.has_section("Desktop Entry"))
        entry = parser["Desktop Entry"]
        self.assertEqual(entry["Type"], "Application")
        self.assertEqual(entry["Name"], "Cost of Print")
        self.assertEqual(entry["Icon"], "@ICON_NAME@")
        self.assertEqual(entry["Exec"], "@LAUNCHER@")
        self.assertEqual(entry["StartupWMClass"], APP_ID)
        self.assertFalse(entry["Terminal"].lower() == "true")

    def test_template_passes_system_validation(self):
        if not _has_program("desktop-file-validate"):
            self.skipTest("desktop-file-validate не установлен")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cost-of-print.desktop"
            entry = install_linux.build_desktop_entry(Path(tmp) / "launcher.sh")
            path.write_text(entry, encoding="utf-8")
            result = subprocess.run(
                ["desktop-file-validate", str(path)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_placeholders_are_substituted(self):
        entry = install_linux.build_desktop_entry(Path("/opt/bin/app.sh"), "my-icon")
        self.assertNotIn("@LAUNCHER@", entry)
        self.assertNotIn("@ICON_NAME@", entry)
        self.assertIn("Exec=/opt/bin/app.sh", entry)
        self.assertIn("Icon=my-icon", entry)


class InstallTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.home = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _dirs(self) -> dict[str, Path]:
        # домашний каталог подменён, чтобы тесты не трогали реальный ~/.local
        return install_linux.app_dirs(system=False, home=self.home)

    def test_user_paths_are_under_local_share(self):
        dirs = self._dirs()
        self.assertEqual(dirs["applications"], self.home / ".local" / "share" / "applications")
        self.assertEqual(dirs["bin"], self.home / ".local" / "bin")
        self.assertEqual(dirs["icons"], self.home / ".local" / "share" / "icons" / "hicolor")

    def test_install_creates_desktop_launcher_and_icons(self):
        dirs = self._dirs()
        for path in dirs.values():
            path.mkdir(parents=True, exist_ok=True)

        launcher = install_linux.write_launcher(dirs["bin"] / APP_ID)
        icons = install_linux.install_icons(dirs["icons"])
        desktop = dirs["applications"] / f"{APP_ID}.desktop"
        desktop.write_text(install_linux.build_desktop_entry(launcher), encoding="utf-8")

        self.assertTrue(launcher.exists())
        self.assertTrue(os.access(launcher, os.X_OK), "лаунчер не исполняемый")
        self.assertIn(str(ROOT / "main.py"), launcher.read_text(encoding="utf-8"))
        self.assertEqual(len(icons), len(install_linux.ICON_SIZES))
        self.assertTrue(all(icon.exists() and icon.stat().st_size > 0 for icon in icons))

        text = desktop.read_text(encoding="utf-8")
        self.assertIn(f"Exec={launcher}", text)
        self.assertIn("StartupWMClass=cost-of-print", text)

    def test_uninstall_removes_installed_files(self):
        dirs = self._dirs()
        for path in dirs.values():
            path.mkdir(parents=True, exist_ok=True)
        install_linux.write_launcher(dirs["bin"] / APP_ID)
        install_linux.install_icons(dirs["icons"])
        desktop = dirs["applications"] / f"{APP_ID}.desktop"
        desktop.write_text("stub", encoding="utf-8")

        self.assertEqual(install_linux.uninstall(system=False, home=self.home), 0)
        self.assertFalse(desktop.exists())
        self.assertFalse((dirs["bin"] / APP_ID).exists())
        self.assertFalse((dirs["icons"] / "48x48" / "apps" / f"{APP_ID}.png").exists())

    def test_uninstall_is_safe_when_nothing_installed(self):
        dirs = self._dirs()
        for path in dirs.values():
            path.mkdir(parents=True, exist_ok=True)
        self.assertEqual(install_linux.uninstall(system=False, home=self.home), 0)

    def test_launcher_is_executable_script(self):
        dirs = self._dirs()
        dirs["bin"].mkdir(parents=True, exist_ok=True)
        launcher = install_linux.write_launcher(dirs["bin"] / APP_ID, python="/usr/bin/python3")
        mode = launcher.stat().st_mode
        self.assertTrue(mode & stat.S_IXUSR)
        self.assertTrue(launcher.read_text(encoding="utf-8").startswith("#!"))


class AppIdTests(unittest.TestCase):
    def test_app_sets_desktop_file_name(self):
        source = (ROOT / "costcalc" / "app.py").read_text(encoding="utf-8")
        self.assertIn("setDesktopFileName(DESKTOP_FILE_NAME)", source)
        self.assertIn('DESKTOP_FILE_NAME = "cost-of-print"', source)


def _has_program(name: str) -> bool:
    from shutil import which

    return which(name) is not None


if __name__ == "__main__":
    unittest.main()