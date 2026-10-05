#!/usr/bin/env python3
"""Генерирует файлы иконки приложения: PNG-набор и многослойный ICO.

Запуск:
    python3 tools/generate_icons.py

Результат:
    costcalc/assets/icon.png          основная иконка 256×256
    costcalc/assets/icon-<size>.png   размеры 16…128 для панелей задач
    costcalc/assets/icon.ico          многослойный ICO (Windows)
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QBuffer, QByteArray, QIODevice  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from costcalc.icons import ASSETS_DIR, BRAND_COLOR, app_icon  # noqa: E402

PNG_SIZES = (16, 24, 32, 48, 64, 128)
MAIN_SIZE = 256
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)


def native_pixmap(size: int):
    """Рисует иконку сразу в нужном размере, без уменьшения большой.

    Мелкие размеры упрощаются автоматически: у иконки есть вариант
    для значков меньше 48 px.
    """
    return app_icon(BRAND_COLOR, size=size).pixmap(size, size)


def png_bytes(size: int) -> bytes:
    """PNG-данные иконки заданного размера."""
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    try:
        if not native_pixmap(size).save(buffer, "PNG"):
            raise RuntimeError("не удалось сохранить PNG")
    finally:
        buffer.close()
    return bytes(data)


def build_ico(images: list[tuple[int, bytes]]) -> bytes:
    """Собирает ICO-контейнер из PNG-изображений."""
    count = len(images)
    header = struct.pack("<HHH", 0, 1, count)
    offset = 6 + 16 * count
    entries = []
    payloads = []
    for size, data in images:
        entries.append(
            struct.pack(
                "<BBBBHHII",
                0 if size >= 256 else size,
                0 if size >= 256 else size,
                0,
                0,
                1,
                32,
                len(data),
                offset,
            )
        )
        payloads.append(data)
        offset += len(data)
    return header + b"".join(entries) + b"".join(payloads)


def main() -> int:
    QApplication([])
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    main_path = ASSETS_DIR / "icon.png"
    native_pixmap(MAIN_SIZE).save(str(main_path), "PNG")
    print(f"{main_path.relative_to(ROOT)}  {MAIN_SIZE}×{MAIN_SIZE}")

    for size in PNG_SIZES:
        path = ASSETS_DIR / f"icon-{size}.png"
        native_pixmap(size).save(str(path), "PNG")
        print(f"{path.relative_to(ROOT)}  {size}×{size}")

    ico_path = ASSETS_DIR / "icon.ico"
    ico_path.write_bytes(build_ico([(size, png_bytes(size)) for size in ICO_SIZES]))
    print(f"{ico_path.relative_to(ROOT)}  слои: {', '.join(str(s) for s in ICO_SIZES)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())