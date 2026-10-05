#!/usr/bin/env python3
"""Установка и удаление ярлыка и иконок приложения в Linux.

    python3 tools/install_linux.py              # в ~/.local (без root)
    python3 tools/install_linux.py --system     # общесистемно (нужен sudo)
    python3 tools/install_linux.py --uninstall  # удалить

Скрипт кладёт рядом:
  * .desktop-файл в ~/.local/share/applications (меню приложений);
  * иконки в ~/.local/share/icons/hicolor/<размер>/apps (панель задач, док);
  * запускающий скрипт ~/.local/bin/cost-of-print.

После установки закрепите приложение в доке: правый клик по нему в списке
приложений → «Закрепить в панели» (GNOME), «Добавить в панель» (KDE).
"""

from __future__ import annotations

import argparse
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "packaging" / "cost-of-print.desktop"
ASSETS = ROOT / "costcalc" / "assets"

APP_ID = "cost-of-print"
APP_NAME = "Cost of Print"
LAUNCHER_NAME = APP_ID
ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)

LAUNCHER_TEMPLATE = """#!/usr/bin/env bash
# Запускает Cost of Print из исходников. Файл создан tools/install_linux.py.
exec {python} {entry} "$@"
"""


def app_dirs(system: bool = False, home: Path | None = None) -> dict[str, Path]:
    """Каталоги установки для пользователя или системы.

    home можно передать явно (используется в тестах), иначе берётся
    домашний каталог с учётом XDG_DATA_HOME и XDG_BIN_HOME.
    """
    if system:
        return {
            "applications": Path("/usr/share/applications"),
            "icons": Path("/usr/share/icons/hicolor"),
            "bin": Path("/usr/local/bin"),
        }
    if home is not None:
        return {
            "applications": home / ".local" / "share" / "applications",
            "icons": home / ".local" / "share" / "icons" / "hicolor",
            "bin": home / ".local" / "bin",
        }
    home = Path.home()
    data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share")
    return {
        "applications": data / "applications",
        "icons": data / "icons" / "hicolor",
        "bin": Path(os.environ.get("XDG_BIN_HOME") or home / ".local" / "bin"),
    }


def build_desktop_entry(launcher: Path, icon_name: str = APP_ID) -> str:
    """Подставляет абсолютные пути в шаблон .desktop-файла."""
    text = TEMPLATE.read_text(encoding="utf-8")
    return text.replace("@LAUNCHER@", str(launcher)).replace("@ICON_NAME@", icon_name)


def write_launcher(target: Path, python: str | None = None) -> Path:
    """Создаёт исполняемый запускающий скрипт."""
    target.parent.mkdir(parents=True, exist_ok=True)
    entry = ROOT / "main.py"
    target.write_text(
        LAUNCHER_TEMPLATE.format(python=python or sys.executable, entry=entry),
        encoding="utf-8",
    )
    target.chmod(target.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return target


def install_icons(icons_root: Path) -> list[Path]:
    """Копирует PNG-иконки в hicolor-тему нужных размеров."""
    written = []
    for size in ICON_SIZES:
        source = ASSETS / f"icon-{size}.png"
        if not source.exists():
            source = ASSETS / "icon.png"
        target = icons_root / f"{size}x{size}" / "apps" / f"{APP_ID}.png"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        written.append(target)
    return written


def refresh_caches(directories: dict[str, Path]) -> None:
    """Обновляет кэши меню приложений и иконок, если утилиты есть."""
    update_desktop = shutil.which("update-desktop-database")
    if update_desktop:
        subprocess.run([update_desktop, str(directories["applications"])], check=False)
    gtk_update = shutil.which("gtk-update-icon-cache")
    if gtk_update and directories["icons"].exists():
        subprocess.run(
            [gtk_update, "-f", "-t", "--ignore-theme-index", str(directories["icons"])],
            check=False,
        )


def install(system: bool = False, python: str | None = None) -> int:
    if not TEMPLATE.exists():
        print(f"Нет шаблона {TEMPLATE}", file=sys.stderr)
        return 1

    if system and hasattr(os, "geteuid") and os.geteuid() != 0:
        print("Для --system нужны права root: запустите через sudo", file=sys.stderr)
        return 1

    directories = app_dirs(system)
    for path in directories.values():
        try:
            path.mkdir(parents=True, exist_ok=True)
        except PermissionError:
            print(f"Нет доступа на запись: {path}", file=sys.stderr)
            return 1

    launcher = write_launcher(directories["bin"] / LAUNCHER_NAME, python)
    icons = install_icons(directories["icons"])
    desktop = directories["applications"] / f"{APP_ID}.desktop"
    desktop.write_text(build_desktop_entry(launcher), encoding="utf-8")
    desktop.chmod(desktop.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    refresh_caches(directories)

    print(f"Установлено: {APP_NAME}")
    print(f"  ярлык:  {desktop}")
    print(f"  запуск: {launcher}")
    print(f"  иконки: {len(icons)} файлов в {directories['icons']}")
    print("\nДальше: откройте меню приложений и найдите «Cost of Print»,")
    print("закрепите его в доке/панели задач правым кликом.")
    if not shutil.which("update-desktop-database"):
        print("\nСовет: поставьте desktop-file-utils, чтобы меню быстрее обновлялось.")
    return 0


def uninstall(system: bool = False, home: Path | None = None) -> int:
    directories = app_dirs(system, home)
    removed = []
    desktop = directories["applications"] / f"{APP_ID}.desktop"
    if desktop.exists():
        desktop.unlink()
        removed.append(desktop)
    launcher = directories["bin"] / LAUNCHER_NAME
    if launcher.exists():
        launcher.unlink()
        removed.append(launcher)
    for size in ICON_SIZES:
        icon = directories["icons"] / f"{size}x{size}" / "apps" / f"{APP_ID}.png"
        if icon.exists():
            icon.unlink()
            removed.append(icon)
    refresh_caches(directories)
    print("Удалено:" if removed else "Ничего не найдено для удаления")
    for path in removed:
        print(f"  {path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Установка ярлыка Cost of Print")
    parser.add_argument("--system", action="store_true", help="общесистемная установка (нужен root)")
    parser.add_argument("--uninstall", action="store_true", help="удалить ярлык и иконки")
    parser.add_argument("--python", default=sys.executable, help="интерпретатор для запускающего скрипта")
    args = parser.parse_args(argv)

    if args.uninstall:
        return uninstall(args.system)

    if not TEMPLATE.exists():
        print(f"Нет шаблона {TEMPLATE}", file=sys.stderr)
        return 1
    return install(args.system, args.python)


if __name__ == "__main__":
    sys.exit(main())