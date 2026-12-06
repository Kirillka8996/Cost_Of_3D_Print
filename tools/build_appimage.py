#!/usr/bin/env python3
"""Сборка AppImage: onedir-бандл PyInstaller, AppDir и appimagetool."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

APP_NAME = "CostOfPrint"
APP_ID = "cost-of-print"
ARCH = "x86_64"

DESKTOP_TEMPLATE = """[Desktop Entry]
Type=Application
Name=Cost of Print
Comment=Расчёт себестоимости и цены 3D-печатных деталей
Exec={app_name}
Icon={app_id}
Terminal=false
Categories=Utility;
StartupWMClass={app_id}
"""

APPRUN_TEMPLATE = """#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/bin/{app_name}" "$@"
"""


def prepare_appdir(binary_dir: Path, appdir: Path, icon: Path) -> Path:
    """Создаёт структуру AppDir и возвращает путь к AppRun."""
    if appdir.exists():
        shutil.rmtree(appdir)

    bin_dir = appdir / "usr" / "bin"
    bin_dir.mkdir(parents=True)
    shutil.copytree(binary_dir, bin_dir, dirs_exist_ok=True)

    icon_dir = appdir / "usr" / "share" / "icons" / "hicolor" / "256x256" / "apps"
    icon_dir.mkdir(parents=True)
    shutil.copy2(icon, icon_dir / f"{APP_ID}.png")

    (appdir / f"{APP_ID}.desktop").write_text(
        DESKTOP_TEMPLATE.format(app_name=APP_NAME, app_id=APP_ID),
        encoding="utf-8",
    )

    apprun = appdir / "AppRun"
    apprun.write_text(APPRUN_TEMPLATE.format(app_name=APP_NAME), encoding="utf-8")
    apprun.chmod(0o755)
    return apprun


def build_appimage(root: Path) -> Path:
    """Собирает onedir-бандл и упаковывает его в AppImage."""
    if sys.platform != "linux":
        raise SystemExit("AppImage собирается только на Linux")

    from build import build_onedir  # локальный импорт, чтобы не было цикла

    binary_dir = build_onedir(clean=True)
    appdir = root / "build" / "AppDir"
    icon = root / "costcalc" / "assets" / "icon.png"
    prepare_appdir(binary_dir, appdir, icon)

    output = root / "dist" / f"{APP_NAME}-{ARCH}.AppImage"
    tool = shutil.which("appimagetool")
    if tool is None:
        raise SystemExit(
            "appimagetool не найден. AppDir подготовлен: "
            f"{appdir}\n"
            "Установите appimagetool и выполните:\n"
            f"  ARCH={ARCH} appimagetool {appdir} {output}"
        )

    env = dict(os.environ, ARCH=ARCH)
    subprocess.run([tool, str(appdir), str(output)], check=True, env=env)
    return output


if __name__ == "__main__":
    raise SystemExit(build_appimage(Path(__file__).resolve().parents[1]))
