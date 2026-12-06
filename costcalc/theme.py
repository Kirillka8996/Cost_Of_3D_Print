"""Цветовые палитры и QSS-стили для светлой и тёмной темы."""

from __future__ import annotations

from string import Template

from .models import THEME_DARK, THEME_LIGHT

DARK: dict[str, str] = {
    "bg": "#0f1117",
    "bg_elevated": "#151823",
    "surface": "#191d28",
    "surface_alt": "#212636",
    "border": "#2a3040",
    "border_strong": "#3a4256",
    "text": "#e9ecf5",
    "text_muted": "#939bb0",
    "text_faint": "#8a93a8",
    "accent": "#4d84ff",
    "accent_hover": "#6595ff",
    "accent_pressed": "#3d70e8",
    "accent_soft": "#1e2a48",
    "on_accent": "#ffffff",
    "success": "#34c98a",
    "success_soft": "#12301f",
    "danger": "#ff6b6b",
    "danger_soft": "#3a1d20",
    "shadow": "rgba(0, 0, 0, 90)",
}

LIGHT: dict[str, str] = {
    "bg": "#f1f3f8",
    "bg_elevated": "#ffffff",
    "surface": "#ffffff",
    "surface_alt": "#f6f7fb",
    "border": "#e3e7f0",
    "border_strong": "#ccd3e1",
    "text": "#131722",
    "text_muted": "#69718a",
    "text_faint": "#6f7890",
    "accent": "#2f6fed",
    "accent_hover": "#2560d8",
    "accent_pressed": "#1f52ba",
    "accent_soft": "#e7efff",
    "on_accent": "#ffffff",
    "success": "#12a150",
    "success_soft": "#e4f6ec",
    "danger": "#d92d20",
    "danger_soft": "#fdecec",
    "shadow": "rgba(15, 23, 42, 40)",
}

THEMES: dict[str, dict[str, str]] = {THEME_DARK: DARK, THEME_LIGHT: LIGHT}

FONT_STACK = (
    "Inter",
    "SF Pro Text",
    "Segoe UI",
    "Roboto",
    "Noto Sans",
    "Ubuntu",
    "DejaVu Sans",
    "Helvetica Neue",
)

_QSS = Template(
    """
* {
    outline: none;
}

QWidget {
    background-color: transparent;
    color: $text;
    font-size: $font_size;
}

QToolTip {
    background-color: $surface_alt;
    color: $text;
    border: 1px solid $border;
    border-radius: $radius_sm;
    padding: 6px 8px;
}

/* ---------- Каркас окна ---------- */
#root {
    background-color: $bg;
}

#sidebar {
    background: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 $bg_elevated,
        stop: 1 $bg
    );
    border-right: 1px solid $border;
}

#sidebarTitle {
    font-size: $font_title;
    font-weight: 700;
    letter-spacing: 0.2px;
}

#sidebarSubtitle {
    color: $text_faint;
    font-size: $font_small;
}

#sidebarSection {
    color: $text_faint;
    font-size: $font_tiny;
    font-weight: 700;
    letter-spacing: 1.1px;
}

#pageTitle {
    font-size: $font_h1;
    font-weight: 700;
}

#pageSubtitle {
    color: $text_muted;
    font-size: $font_small;
}

/* ---------- Навигация ---------- */
#navButton {
    text-align: left;
    padding: 11px 14px;
    border: none;
    border-radius: $radius_md;
    background-color: transparent;
    color: $text_muted;
    font-size: $font_size;
    font-weight: 600;
}

#navButton:hover {
    background-color: $surface_alt;
    color: $text;
}

#navButton:checked {
    background-color: $accent_soft;
    color: $accent;
}

#navButton:focus {
    border: 1px solid $accent;
}

/* ---------- Карточки ---------- */
#card {
    background-color: $surface;
    border: none;
    border-radius: $radius_lg;
}

#cardTitle {
    font-size: $font_h3;
    font-weight: 700;
}

#cardHint, #hint {
    color: $text_muted;
    font-size: $font_small;
}

#cardAccent {
    background-color: $accent_soft;
    border: 1px solid $accent;
    border-radius: $radius_lg;
}

#fieldLabel {
    color: $text_muted;
    font-size: $font_small;
    font-weight: 600;
}

#fieldSuffix {
    color: $text_muted;
    font-weight: 600;
}

#divider {
    background-color: $border;
    max-height: 1px;
    min-height: 1px;
    border: none;
}

#summaryLabel {
    color: $text_muted;
    font-size: $font_small;
}

#summaryValue {
    font-weight: 600;
}

#dbPath {
    color: $text_muted;
    font-family: monospace;
    font-size: $font_small;
    font-weight: 400;
}

#totalLabel {
    font-size: $font_h3;
    font-weight: 700;
}

#totalValue {
    font-size: $font_h1;
    font-weight: 700;
    color: $text;
}

#priceLabel {
    font-size: $font_h3;
    font-weight: 700;
    color: $text_muted;
}

#priceValue {
    font-size: $font_display;
    font-weight: 700;
    color: $accent;
}

#priceHint {
    color: $text_muted;
    font-size: $font_small;
}

#pricePanel {
    background-color: $accent_soft;
    border: 1px solid $accent;
    border-radius: $radius_lg;
}

#pricePanel[empty="true"] {
    background-color: $surface_alt;
    border-color: $border;
}

#priceValue[empty="true"] {
    color: $text_faint;
}

#totalPanel {
    background-color: $surface_alt;
    border: none;
    border-radius: $radius_md;
}

#metricTile {
    background-color: $surface_alt;
    border: none;
    border-radius: $radius_md;
}

#metricLabel {
    color: $text_muted;
    font-size: $font_small;
}

#metricValue {
    color: $text;
    font-size: $font_h3;
    font-weight: 700;
}

#badge {
    background-color: $success_soft;
    color: $success;
    border-radius: $radius_pill;
    padding: 4px 10px;
    font-size: $font_small;
    font-weight: 700;
}

#errorLabel {
    color: $danger;
    font-size: $font_small;
}

/* ---------- Поля ввода ---------- */
QLineEdit {
    background-color: $surface_alt;
    border: 1px solid $border;
    border-radius: $radius_md;
    padding: 9px 12px;
    selection-background-color: $accent;
    selection-color: $on_accent;
}

QLineEdit:hover {
    border-color: $border_strong;
}

QLineEdit:focus {
    border-color: $accent;
    background-color: $surface;
}

#amountField {
    background-color: $surface_alt;
    border: 1px solid $border;
    border-radius: $radius_md;
}

#amountField:hover {
    border-color: $border_strong;
}

#amountField[focused="true"] {
    border-color: $accent;
    background-color: $surface;
}

#amountField QLineEdit {
    background-color: transparent;
    border: none;
    padding: 10px 4px 10px 12px;
}

#amountFieldLarge {
    background-color: $surface_alt;
    border: 1px solid $border;
    border-radius: $radius_md;
}

#amountFieldLarge:hover {
    border-color: $border_strong;
}

#amountFieldLarge[focused="true"] {
    border-color: $accent;
    background-color: $surface;
}

#amountFieldLarge QLineEdit {
    background-color: transparent;
    border: none;
    padding: 14px 4px 14px 14px;
    font-size: $font_h1;
    font-weight: 700;
}

#amountFieldLarge #fieldSuffix {
    font-size: $font_h3;
    color: $text_muted;
}

QSpinBox {
    background-color: $surface_alt;
    border: 1px solid $border;
    border-radius: $radius_md;
    padding: 8px 10px;
}

QSpinBox:focus {
    border-color: $accent;
}

/* ---------- Сегментированный переключатель ---------- */
#segmented {
    background-color: $surface_alt;
    border: 1px solid $border;
    border-radius: $radius_pill;
}

#segmentButton {
    border: none;
    border-radius: $radius_pill;
    padding: 8px 18px;
    background-color: transparent;
    color: $text_muted;
    font-weight: 600;
}

#segmentButton:hover {
    color: $text;
}

#segmentButton:checked {
    background-color: $accent;
    color: $on_accent;
}

#segmentButton:focus {
    border: 1px solid $accent;
}

#segmentButton:checked:focus {
    border-color: $on_accent;
}

/* ---------- Тумблер ---------- */
#switchText {
    color: $text;
    font-weight: 600;
}

/* ---------- Кнопки ---------- */
QPushButton {
    background-color: $surface_alt;
    border: 1px solid $border;
    border-radius: $radius_md;
    padding: 10px 18px;
    color: $text;
    font-weight: 600;
}

QPushButton:hover {
    border-color: $border_strong;
    background-color: $surface_alt;
}

QPushButton:pressed {
    background-color: $border;
}

QPushButton:disabled {
    color: $text_faint;
    border-color: $border;
}

QPushButton:focus {
    border-color: $accent;
}

#primaryButton {
    background-color: $accent;
    border: 1px solid $accent;
    color: $on_accent;
}

#primaryButton:hover {
    background-color: $accent_hover;
    border-color: $accent_hover;
}

#primaryButton:pressed {
    background-color: $accent_pressed;
    border-color: $accent_pressed;
}

#primaryButton:focus {
    border-color: $on_accent;
}

#linkButton {
    background-color: transparent;
    border: none;
    color: $accent;
    padding: 6px 4px;
    font-weight: 600;
}

#linkButton:hover,
#linkButton:focus {
    color: $accent_hover;
    text-decoration: underline;
}

#linkButton[danger="true"] {
    color: $danger;
}

#linkButton[danger="true"]:hover,
#linkButton[danger="true"]:focus {
    color: $danger;
    text-decoration: underline;
}

#statusLabel {
    color: $success;
    font-size: $font_small;
    font-weight: 600;
}

/* ---------- Калькулятор ---------- */
#calcDisplay {
    background-color: $surface_alt;
    border: 1px solid $border;
    border-radius: $radius_md;
    padding: 12px 16px;
    font-size: $font_h1;
    font-weight: 700;
}

#calcDisplay:hover {
    border-color: $border_strong;
}

#calcDisplay:focus {
    border-color: $accent;
    background-color: $surface;
}

#calcPreview {
    color: $text_muted;
    font-size: $font_h3;
    font-weight: 600;
}

#calcButton {
    background-color: $surface_alt;
    border: 1px solid $border;
    border-radius: $radius_md;
    padding: 10px 12px;
    font-size: $font_h3;
    font-weight: 600;
}

#calcButton:hover {
    border-color: $border_strong;
    background-color: $surface;
}

#calcButton:pressed {
    background-color: $border;
}

#calcButton:focus {
    border-color: $accent;
}

#calcButton[kind="operator"] {
    color: $accent;
}

#calcButton[kind="clear"] {
    color: $danger;
}

#calcButton[kind="equals"] {
    background-color: $accent;
    border-color: $accent;
    color: $on_accent;
}

#calcButton[kind="equals"]:hover {
    background-color: $accent_hover;
    border-color: $accent_hover;
}

#calcButton[kind="equals"]:pressed {
    background-color: $accent_pressed;
    border-color: $accent_pressed;
}

#calcHistory {
    background-color: $surface_alt;
    border: 1px solid $border;
    border-radius: $radius_md;
    padding: 4px;
}

#calcHistory::item {
    padding: 8px 10px;
    border-radius: $radius_sm;
    color: $text;
}

#calcHistory::item:hover {
    background-color: $surface;
}

#calcHistory::item:selected {
    background-color: $accent_soft;
    color: $accent;
}

#calcHistory::item:disabled {
    color: $text_faint;
    background-color: transparent;
}

/* ---------- Скроллбар ---------- */
QScrollArea {
    background-color: transparent;
    border: none;
}

QScrollBar:vertical {
    background-color: transparent;
    width: 10px;
    margin: 4px 2px 4px 0;
}

QScrollBar::handle:vertical {
    background-color: $border_strong;
    border-radius: 5px;
    min-height: 40px;
}

QScrollBar::handle:vertical:hover {
    background-color: $text_faint;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background-color: transparent;
    height: 0;
}
"""
)

_BASE_FONT_PT = {
    "font_tiny": 8.0,
    "font_small": 9.0,
    "font_size": 10.5,
    "font_h3": 12.0,
    "font_h2": 15.0,
    "font_h1": 18.0,
    "font_title": 13.0,
    "font_display": 32.0,
}

_BASE_METRICS_PX = {
    "radius_sm": 6.0,
    "radius_md": 10.0,
    "radius_lg": 16.0,
    "radius_pill": 14.0,
}

MIN_SCALE = 0.8
MAX_SCALE = 1.6


def clamp_scale(scale: float) -> float:
    """Ограничивает масштаб интерфейса разумными пределами."""
    try:
        value = float(scale)
    except (TypeError, ValueError):
        return 1.0
    return max(MIN_SCALE, min(MAX_SCALE, value))


def box_scale(scale: float | None = None) -> float:
    """Множитель для отступов и радиусов (растёт медленнее шрифтов)."""
    value = clamp_scale(_current_scale if scale is None else scale)
    return 1.0 + (value - 1.0) * 0.6


def _sizes(dark: bool, scale: float = 1.0) -> dict[str, str]:
    """Размеры шрифтов (pt) и отступов (px) с учётом масштаба."""
    scale = clamp_scale(scale)
    box = box_scale(scale)
    sizes: dict[str, str] = {
        name: f"{value * scale:.1f}pt" for name, value in _BASE_FONT_PT.items()
    }
    sizes.update({name: f"{value * box:.0f}px" for name, value in _BASE_METRICS_PX.items()})
    sizes["bg"] = DARK["bg"] if dark else LIGHT["bg"]
    return sizes


def build_qss(theme: str, scale: float = 1.0) -> str:
    """Возвращает QSS для указанной темы и масштаба интерфейса."""
    dark = theme != THEME_LIGHT
    tokens = {**(DARK if dark else LIGHT), **_sizes(dark, scale)}
    return _QSS.safe_substitute(**tokens)


_current_theme = THEME_DARK
_current_scale = 1.0


def set_current_theme(theme: str) -> dict[str, str]:
    """Запоминает активную тему для виджетов с ручной отрисовкой."""
    global _current_theme
    _current_theme = theme if theme in THEMES else THEME_DARK
    return THEMES[_current_theme]


def set_current_scale(scale: float) -> float:
    """Запоминает масштаб интерфейса для виджетов с ручной отрисовкой."""
    global _current_scale
    _current_scale = clamp_scale(scale)
    return _current_scale


def current_theme() -> str:
    return _current_theme


def current_scale() -> float:
    return _current_scale


def current_palette() -> dict[str, str]:
    return THEMES[_current_theme]