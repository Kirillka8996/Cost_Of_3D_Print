"""Иконки, рисуемые кодом: иконка приложения и пункты навигации."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF, QPointF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QTransform,
)

from .theme import current_palette

NAV_ICON_SIZE = 20
APP_ICON_SIZE = 256
ASSETS_DIR = Path(__file__).resolve().parent / "assets"
APP_ICON_FILE = ASSETS_DIR / "icon.png"

# Универсальная иконка приложения: не зависит от темы интерфейса
BRAND_COLOR = "#3f74f0"
DETAIL_COLOR = "#c9d9fb"
MONEY_COLOR = "#17a34b"

# Прямоугольник, в котором нарисован знак доллара (y от -2 до 102)
_DOLLAR_BOX = 104.0
_DOLLAR_STROKE = 16.0


def app_icon(accent: str = BRAND_COLOR, size: int = APP_ICON_SIZE) -> QIcon:
    """Рисует иконку приложения: 3D-принтер, печатающий знак доллара."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)

    unit = size / APP_ICON_SIZE
    radius = size * 0.22

    background = QPainterPath()
    background.addRoundedRect(0.0, 0.0, float(size), float(size), radius, radius)
    gradient = QLinearGradient(0.0, 0.0, 0.0, float(size))
    top_color = QColor(accent).lighter(118)
    bottom_color = QColor(accent).darker(122)
    gradient.setColorAt(0.0, top_color)
    gradient.setColorAt(1.0, bottom_color)
    painter.fillPath(background, gradient)

    # на мелких значках детали корпуса только мешают: оставляем силуэт
    # и крупный жирный знак доллара
    small = size < 48
    _draw_printer(painter, unit, accent, simple=small)
    _draw_dollar(
        painter,
        unit,
        128.0 * unit,
        131.0 * unit,
        (80.0 if small else 72.0) * unit,
        QColor(MONEY_COLOR),
        bold=2.0 if size < 24 else (1.5 if small else 1.0),
    )

    painter.setBrush(Qt.NoBrush)
    pen = QPen(QColor(255, 255, 255, 70))
    pen.setWidthF(max(1.0, 2.0 * unit))
    painter.setPen(pen)
    painter.drawPath(background)
    painter.end()

    return QIcon(pixmap)


def _draw_printer(painter: QPainter, unit: float, accent: str, simple: bool = False) -> None:
    """Корпус принтера с направляющей балкой, соплом и столом."""
    body = QPainterPath()
    body.addRoundedRect(40.0 * unit, 60.0 * unit, 176.0 * unit, 128.0 * unit, 16.0 * unit, 16.0 * unit)
    painter.fillPath(body, QColor(255, 255, 255))

    if simple:
        _draw_feet(painter, unit)
        return

    detail = QColor(accent).lighter(190)
    detail.setAlpha(235)

    # направляющая балка с печатающей головкой
    gantry = QPainterPath()
    gantry.addRoundedRect(56.0 * unit, 74.0 * unit, 144.0 * unit, 16.0 * unit, 8.0 * unit, 8.0 * unit)
    painter.fillPath(gantry, detail)

    nozzle = QPolygonF(
        [
            QPointF(120.0 * unit, 90.0 * unit),
            QPointF(136.0 * unit, 90.0 * unit),
            QPointF(132.0 * unit, 110.0 * unit),
            QPointF(124.0 * unit, 110.0 * unit),
        ]
    )
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(accent).darker(135))
    painter.drawPolygon(nozzle)

    # стол: на нём и «печатается» знак доллара
    bed = QPainterPath()
    bed.addRoundedRect(66.0 * unit, 168.0 * unit, 124.0 * unit, 10.0 * unit, 5.0 * unit, 5.0 * unit)
    painter.setBrush(QColor(accent).darker(112))
    painter.fillPath(bed, painter.brush())

    _draw_feet(painter, unit)


def _draw_feet(painter: QPainter, unit: float) -> None:
    """Ножки корпуса принтера."""
    for left in (56.0, 168.0):
        foot = QPainterPath()
        foot.addRoundedRect(left * unit, 188.0 * unit, 32.0 * unit, 16.0 * unit, 6.0 * unit, 6.0 * unit)
        painter.fillPath(foot, QColor(255, 255, 255))


def _dollar_path() -> QPainterPath:
    """Знак доллара в нормализованном квадрате 0…100 по ширине."""
    path = QPainterPath()
    path.moveTo(76.0, 24.0)
    path.cubicTo(70.0, 12.0, 59.0, 8.0, 47.0, 8.0)
    path.cubicTo(29.0, 8.0, 19.0, 19.0, 19.0, 32.0)
    path.cubicTo(19.0, 46.0, 31.0, 51.0, 50.0, 55.0)
    path.cubicTo(69.0, 59.0, 81.0, 64.0, 81.0, 76.0)
    path.cubicTo(81.0, 89.0, 70.0, 96.0, 53.0, 96.0)
    path.cubicTo(38.0, 96.0, 27.0, 91.0, 22.0, 82.0)
    path.moveTo(50.0, -2.0)
    path.lineTo(50.0, 102.0)
    return path


def _draw_dollar(
    painter: QPainter,
    unit: float,
    cx: float,
    cy: float,
    height: float,
    color: QColor,
    bold: float = 1.0,
) -> None:
    """Рисует знак доллара обводкой, отцентрованный по (cx, cy)."""
    scale = height / _DOLLAR_BOX
    transform = QTransform()
    transform.translate(cx - 50.0 * scale, cy - 50.0 * scale)
    transform.scale(scale, scale)

    pen = QPen(color)
    pen.setWidthF(_DOLLAR_STROKE * bold * scale)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    painter.drawPath(transform.map(_dollar_path()))


def _draw_calc_icon(painter: QPainter, size: int, unit: float, color: str) -> None:
    """Иконка калькулятора: корпус с экраном и сеткой кнопок."""
    c = QColor(color)

    # корпус калькулятора
    body = QPainterPath()
    body.addRoundedRect(3.0 * unit, 3.0 * unit, 14.0 * unit, 14.0 * unit, 3.0 * unit, 3.0 * unit)
    painter.fillPath(body, QColor(255, 255, 255))
    painter.setPen(QPen(c))
    painter.setBrush(Qt.NoBrush)
    painter.drawRoundedRect(QRectF(3.0 * unit, 3.0 * unit, 14.0 * unit, 14.0 * unit), 3.0 * unit, 3.0 * unit)

    # экран с нулём
    screen = QPainterPath()
    screen.addRoundedRect(5.0 * unit, 5.0 * unit, 10.0 * unit, 5.0 * unit, 2.0 * unit, 2.0 * unit)
    painter.fillPath(screen, c.lighter(150))
    painter.setPen(QPen(c))
    font = painter.font()
    font.setPixelSize(max(5, int(4.5 * unit)))
    painter.setFont(font)
    painter.drawText(QRectF(5.0 * unit, 5.0 * unit, 10.0 * unit, 5.0 * unit),
                     Qt.AlignCenter, "0")

    # кнопки: два ряда по три
    painter.setBrush(c.darker(120))
    for bx in (5.0 * unit, 9.0 * unit, 13.0 * unit):
        for by in (11.0 * unit, 15.0 * unit):
            painter.drawRoundedRect(QRectF(bx, by, 3.0 * unit, 3.0 * unit), 1.0 * unit, 1.0 * unit)


def load_app_icon() -> QIcon:
    """Берёт иконку из assets/icon.png, иначе рисует её на лету."""
    if APP_ICON_FILE.exists():
        icon = QIcon(str(APP_ICON_FILE))
        if not icon.isNull():
            return icon
    return app_icon()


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
    elif name == "calculator":
        _draw_calc_icon(painter, size, unit, color)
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