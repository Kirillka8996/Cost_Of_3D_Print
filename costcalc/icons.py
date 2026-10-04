"""Иконки, нарисованные кодом: иконка приложения и пункты навигации."""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

from .theme import current_palette

NAV_ICON_SIZE = 20
APP_ICON_SIZE = 128


def app_icon(accent: str, size: int = APP_ICON_SIZE) -> QIcon:
    """Иконка приложения: изометрический куб."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)

    background = QPainterPath()
    background.addRoundedRect(0.0, 0.0, float(size), float(size), size * 0.23, size * 0.23)
    painter.fillPath(background, QColor("#11141c"))

    scale = size / APP_ICON_SIZE
    cx, cy, side = 64.0 * scale, 70.0 * scale, 34.0 * scale
    top = QPolygonF(
        [
            QPointF(cx, cy - side),
            QPointF(cx + side * 0.92, cy - side * 0.5),
            QPointF(cx, cy),
            QPointF(cx - side * 0.92, cy - side * 0.5),
        ]
    )
    left = QPolygonF(
        [
            QPointF(cx - side * 0.92, cy - side * 0.5),
            QPointF(cx, cy),
            QPointF(cx, cy + side * 0.9),
            QPointF(cx - side * 0.92, cy + side * 0.4),
        ]
    )
    right = QPolygonF(
        [
            QPointF(cx + side * 0.92, cy - side * 0.5),
            QPointF(cx, cy),
            QPointF(cx, cy + side * 0.9),
            QPointF(cx + side * 0.92, cy + side * 0.4),
        ]
    )

    base = QColor(accent)
    painter.setPen(Qt.NoPen)
    painter.setBrush(base.lighter(135))
    painter.drawPolygon(top)
    painter.setBrush(base.darker(135))
    painter.drawPolygon(left)
    painter.setBrush(base.darker(185))
    painter.drawPolygon(right)

    painter.setBrush(Qt.NoBrush)
    pen = QPen(QColor(255, 255, 255, 60))
    pen.setWidthF(2 * scale)
    painter.setPen(pen)
    painter.drawPath(background)
    painter.end()

    return QIcon(pixmap)


def nav_icon(name: str, color: str | None = None, size: int = NAV_ICON_SIZE) -> QIcon:
    """Иконка пункта навигации: «calc» — куб, «settings» — ползунки."""
    palette = current_palette()
    color = color or palette["text_muted"]

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color))
    pen.setWidthF(max(1.4, size / 12.0))
    pen.setCapStyle(Qt.RoundCap)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)

    unit = size / 20.0
    if name == "calc":
        _draw_cube(painter, size, unit, color)
    else:
        _draw_sliders(painter, unit, color)
    painter.end()

    return QIcon(pixmap)


def _draw_cube(painter: QPainter, size: int, unit: float, color: str) -> None:
    cx, cy, side = size / 2.0, size / 2.0 + unit * 0.6, size * 0.34
    top = QPolygonF(
        [
            QPointF(cx, cy - side),
            QPointF(cx + side * 0.92, cy - side * 0.5),
            QPointF(cx, cy),
            QPointF(cx - side * 0.92, cy - side * 0.5),
        ]
    )
    left = QPolygonF(
        [
            QPointF(cx - side * 0.92, cy - side * 0.5),
            QPointF(cx, cy),
            QPointF(cx, cy + side * 0.9),
            QPointF(cx - side * 0.92, cy + side * 0.4),
        ]
    )
    right = QPolygonF(
        [
            QPointF(cx + side * 0.92, cy - side * 0.5),
            QPointF(cx, cy),
            QPointF(cx, cy + side * 0.9),
            QPointF(cx + side * 0.92, cy + side * 0.4),
        ]
    )
    painter.setBrush(QColor(color))
    painter.setOpacity(0.22)
    painter.drawPolygon(left)
    painter.drawPolygon(right)
    painter.setOpacity(1.0)
    painter.drawPolygon(top)
    painter.setBrush(Qt.NoBrush)
    painter.drawPolygon(left)
    painter.drawPolygon(right)
    painter.drawPolygon(top)


def _draw_sliders(painter: QPainter, unit: float, color: str) -> None:
    rows = ((5.0, 0.3), (10.0, 0.72), (15.0, 0.45))
    for y, knob in rows:
        painter.drawLine(QPointF(3.0 * unit, y * unit), QPointF(17.0 * unit, y * unit))
        center = QPointF(3.0 * unit + (17.0 - 3.0) * knob * unit, y * unit)
        painter.setBrush(QColor(color))
        painter.drawEllipse(center, unit * 1.9, unit * 1.9)
        painter.setBrush(Qt.NoBrush)