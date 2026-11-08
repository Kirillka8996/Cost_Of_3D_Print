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


def money(value: float, decimals: int = 2) -> str:
    """«1 234,50 ₽» — с неразрывными пробелами и запятой."""
    integer, fraction, negative = _split(value, decimals)
    sign = "-" if negative else ""
    body = f"{integer}{',' + fraction if decimals else ''}"
    return f"{sign}{body}{NBSP}₽"


def percent(value: float, decimals: int = 1) -> str:
    integer, fraction, negative = _split(value, decimals)
    sign = "-" if negative else ""
    body = f"{integer}{',' + fraction if decimals else ''}"
    return f"{sign}{body}%"


def hours_text(hours: float) -> str:
    """«2,5 ч» для подсказок."""
    if abs(hours - round(hours)) < 1e-9:
        return f"{int(round(hours))}{NBSP}ч"
    return f"{hours:.2f}".replace(".", ",") + f"{NBSP}ч"


def price_per_gram_text(value: float) -> str:
    if value <= 0:
        return "—"
    return money(value) + f" / {NBSP}г"