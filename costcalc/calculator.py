"""Расчёт себестоимости печати и итоговой цены."""

from __future__ import annotations

from dataclasses import dataclass

from .models import MARKUP_CURRENCY, MARKUP_PERCENT, Settings


@dataclass(frozen=True)
class CostBreakdown:
    """Детализация себестоимости печати."""

    plastic_cost: float = 0.0
    amortization_cost: float = 0.0
    electricity_cost: float = 0.0
    total_cost: float = 0.0
    plastic_grams: float = 0.0
    hours: float = 0.0

    @property
    def cost_per_gram(self) -> float:
        if self.plastic_grams <= 0:
            return 0.0
        return self.total_cost / self.plastic_grams

    @property
    def cost_per_hour(self) -> float:
        if self.hours <= 0:
            return 0.0
        return self.total_cost / self.hours


@dataclass(frozen=True)
class MarkupResult:
    """Результат применения наценки."""

    markup_amount: float = 0.0
    markup_percent: float = 0.0
    final_price: float = 0.0
    margin: float = 0.0
    price_per_gram: float = 0.0


def calculate(grams: float, hours: float, settings: Settings) -> CostBreakdown:
    """Считает себестоимость печати.

    Себестоимость складывается из пластика (по весу расхода), амортизации
    принтера (₽/час) и электричества (мощность в Вт × тариф ₽/кВт·ч × часы).
    """
    grams = max(0.0, float(grams))
    hours = max(0.0, float(hours))

    plastic_cost = grams * settings.plastic_price_per_gram()
    amortization_cost = max(0.0, settings.printer_amortization_hour) * hours
    electricity_cost = settings.electricity_cost_per_hour() * hours
    total_cost = plastic_cost + amortization_cost + electricity_cost

    return CostBreakdown(
        plastic_cost=plastic_cost,
        amortization_cost=amortization_cost,
        electricity_cost=electricity_cost,
        total_cost=total_cost,
        plastic_grams=grams,
        hours=hours,
    )


def apply_markup(
    total_cost: float,
    value: float,
    mode: str = MARKUP_PERCENT,
    grams: float = 0.0,
) -> MarkupResult:
    """Начисляет наценку на себестоимость.

    mode: MARKUP_PERCENT — value в процентах, MARKUP_CURRENCY — value в рублях.
    """
    total_cost = max(0.0, float(total_cost))
    value = float(value)

    if mode == MARKUP_CURRENCY:
        markup_amount = max(0.0, value)
    elif mode == MARKUP_PERCENT:
        markup_amount = total_cost * max(0.0, value) / 100.0
    else:
        raise ValueError(f"Неизвестный режим наценки: {mode!r}")

    final_price = total_cost + markup_amount
    markup_percent = (markup_amount / total_cost * 100.0) if total_cost > 0 else 0.0
    margin = (final_price - total_cost) / final_price * 100.0 if final_price > 0 else 0.0
    price_per_gram = final_price / grams if grams > 0 else 0.0

    return MarkupResult(
        markup_amount=markup_amount,
        markup_percent=markup_percent,
        final_price=final_price,
        margin=margin,
        price_per_gram=price_per_gram,
    )


def estimate_hourly_price(settings: Settings, hours: float = 1.0) -> float:
    """Стоимость часа печати с учётом пластика (по скорости печати)."""
    speed = max(0.0, settings.print_speed_grams_per_hour)
    plastic_per_hour = speed * settings.plastic_price_per_gram()
    return plastic_per_hour + settings.hourly_overhead() * max(0.0, hours)