"""Форматирование денежных значений и процентов для интерфейса."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

NBSP = "\u00a0"


def _split(value: float, decimals: int) -> tuple[str, str, bool]:
    """Делит число на целую и дробную части с округлением half-up."""
    quantum = Decimal(1).scaleb(-decimals)
    quantized = Decimal(repr(float(value))).quantize(quantum, rounding=ROUND_HALF_UP)
    text = f"{abs(quantized):,.{decimals}f}"
    integer, _, fraction = text.partition(".")
    integer = integer.replace(",", NBSP)
    return integer, fraction, quantized < 0 and quantized != 0


def number(value: float, decimals: int = 2) -> str:
    """«1 234,50» — число без единиц измерения, с неразрывными пробелами."""
    integer, fraction, negative = _split(value, decimals)
    sign = "-" if negative else ""
    return f"{sign}{integer}{',' + fraction if decimals else ''}"


def money(value: float, decimals: int = 2) -> str:
    """«1 234,50 ₽» — с неразрывными пробелами и запятой."""
    return f"{number(value, decimals)}{NBSP}₽"


def percent(value: float, decimals: int = 1) -> str:
    return f"{number(value, decimals)}%"


def hours_text(hours: float) -> str:
    """«2,5 ч» для подсказок."""
    if abs(hours - round(hours)) < 1e-9:
        return f"{int(round(hours))}{NBSP}ч"
    text = f"{hours:.2f}".rstrip("0").rstrip(".").replace(".", ",")
    return text + f"{NBSP}ч"


def grams_text(grams: float) -> str:
    """«120 г» без лишних нулей."""
    text = f"{max(0.0, float(grams)):.1f}".rstrip("0").rstrip(".")
    return f"{text.replace('.', ',')}{NBSP}г"


def price_per_gram_text(value: float) -> str:
    if value <= 0:
        return "—"
    return money(value) + f" / {NBSP}г"