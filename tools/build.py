#!/usr/bin/env python3
"""Сборка Cost of Print через PyInstaller.

По умолчанию собирается папка ``dist/CostOfPrint``. Флаги ``--onefile`` и
``--appimage`` включают альтернативные форматы. PyInstaller импортируется
лениво, чтобы ``--help`` работал без установленных зависимостей сборки.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "packaging" / "cost-of-print.spec"
ASSETS = ROOT / "costcalc" / "assets"
DIST = ROOT / "dist"
BUILD = ROOT / "build"
APP_NAME = "CostOfPrint"


def _require_pyinstaller() -> None:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        raise SystemExit(
            "PyInstaller не установлен. Установите зависимости для сборки:\n"
            "  pip install -r requirements-dev.txt"
        )


def _icon() -> Path:
    return ASSETS / ("icon.ico" if sys.platform == "win32" else "icon.png")


def build_onedir(clean: bool = True) -> Path:
    """Собирает папку с исполняемым файлом и библиотеками."""
    _require_pyinstaller()
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--distpath",
        str(DIST),
        "--workpath",
        str(BUILD),
    ]
    if clean:
        command.append("--clean")
    command.append(str(SPEC))
    subprocess.run(command, cwd=ROOT, check=True)
    return DIST / APP_NAME


def build_onefile(clean: bool = True) -> Path:
    """Собирает один исполняемый файл."""
    _require_pyinstaller()
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--windowed",
        "--name",
        APP_NAME,
        "--add-data",
        f"{ASSETS}{os.pathsep}costcalc/assets",
        "--distpath",
        str(DIST),
        "--workpath",
        str(BUILD),
    ]
    if clean:
        command.append("--clean")
    icon = _icon()
    if icon.exists() and sys.platform in ("win32", "darwin"):
        command.extend(["--icon", str(icon)])
    command.append(str(ROOT / "main.py"))
    subprocess.run(command, cwd=ROOT, check=True)
    suffix = ".exe" if sys.platform == "win32" else ""
    return DIST / f"{APP_NAME}{suffix}"


def build_appimage() -> Path:
    """Собирает onedir-бандл и упаковывает его в AppImage."""
    from build_appimage import build_appimage as _build_appimage

    return _build_appimage(ROOT)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Собрать Cost of Print через PyInstaller."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--onefile",
        action="store_true",
        help="собрать одним исполняемым файлом",
    )
    mode.add_argument(
        "--appimage",
        action="store_true",
        help="собрать AppImage для Linux (нужен appimagetool)",
    )
    parser.add_argument(
        "--no-clean",
        action="store_true",
        help="не очищать кэш PyInstaller перед сборкой",
    )
    args = parser.parse_args(argv)

    clean = not args.no_clean
    if args.appimage:
        if sys.platform != "linux":
            parser.error("AppImage собирается только на Linux")
        result = build_appimage()
    elif args.onefile:
        result = build_onefile(clean)
    else:
        result = build_onedir(clean)
    print(f"Готово: {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
