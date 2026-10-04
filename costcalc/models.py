"""Модели данных приложения."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields, replace
from typing import Any, Mapping

THEME_DARK = "dark"
THEME_LIGHT = "light"

MARKUP_PERCENT = "percent"
MARKUP_CURRENCY = "currency"


def parse_number(text: Any) -> float:
    """Разбирает число из строки пользовательского ввода.

    Поддерживает запятую как десятичный разделитель, пробелы-разделители
    тысяч, неразрывные пробелы и знак минус.
    """
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        return float(text)
    if text is None:
        return 0.0
    raw = str(text).strip()
    if not raw:
        return 0.0
    raw = raw.replace("\u00a0", " ").replace("\u202f", " ").replace(" ", "")
    raw = raw.replace(",", ".")
    if raw.count(".") > 1:
        head, _, tail = raw.rpartition(".")
        raw = head.replace(".", "") + "." + tail
    negative = raw.startswith("-")
    if negative or raw.startswith("+"):
        raw = raw[1:]
    cleaned = "".join(ch for ch in raw if ch.isdigit() or ch == ".")
    if not cleaned:
        return 0.0
    try:
        value = float(cleaned)
    except ValueError:
        return 0.0
    return -value if negative else value


@dataclass(frozen=True)
class Settings:
    """Настройки, влияющие на расчёт и вид приложения."""

    plastic_spool_price: float = 1500.0
    plastic_spool_weight: float = 1000.0
    printer_amortization_hour: float = 120.0
    printer_power_watts: float = 250.0
    electricity_tariff_kwh: float = 6.0
    printer_price: float = 0.0
    printer_lifetime_hours: float = 0.0
    print_speed_grams_per_hour: float = 20.0
    theme: str = THEME_DARK
    ui_scale: float = 1.0

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any] | None) -> "Settings":
        data = data or {}
        known = {f.name: f.type for f in fields(cls)}
        kwargs: dict[str, Any] = {}
        for name, type_hint in known.items():
            if name not in data:
                continue
            raw = data[name]
            if name == "theme":
                kwargs[name] = str(raw) if str(raw) in (THEME_DARK, THEME_LIGHT) else cls.theme
            elif "float" in str(type_hint):
                kwargs[name] = max(0.0, parse_number(raw))
            else:
                kwargs[name] = raw
        return replace(cls(), **kwargs)

    def plastic_price_per_gram(self) -> float:
        if self.plastic_spool_weight <= 0:
            return 0.0
        return self.plastic_spool_price / self.plastic_spool_weight

    def amortization_from_lifetime(self) -> float:
        """Амортизация в ₽/час, посчитанная из цены принтера и ресурса."""
        if self.printer_price <= 0 or self.printer_lifetime_hours <= 0:
            return 0.0
        return self.printer_price / self.printer_lifetime_hours

    def hourly_overhead(self) -> float:
        """Стоимость часа печати без учёта пластика."""
        return self.printer_amortization_hour + self.electricity_cost_per_hour()

    def electricity_cost_per_hour(self) -> float:
        return max(0.0, self.printer_power_watts) / 1000.0 * max(0.0, self.electricity_tariff_kwh)