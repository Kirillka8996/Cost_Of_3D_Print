"""Расчёт себестоимости печати и итоговой цены."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .models import MARKUP_CURRENCY, MARKUP_PERCENT, Settings


@dataclass(frozen=True)
class CostBreakdown:
    """Детализация себестоимости печати.

    Поля plastic_cost, amortization_cost, electricity_cost, delivery_cost,
    other_costs и total_cost относятся к одной партии; свойства total_*
    пересчитывают суммы на все партии.
    """

    plastic_cost: float = 0.0
    amortization_cost: float = 0.0
    electricity_cost: float = 0.0
    total_cost: float = 0.0
    plastic_grams: float = 0.0
    hours: float = 0.0
    quantity: int = 1
    batches: int = 1
    delivery_cost: float = 0.0
    other_costs: float = 0.0

    @property
    def total_quantity(self) -> int:
        """Сколько всего деталей во всех партиях."""
        return self.quantity * self.batches

    @property
    def total_plastic_cost(self) -> float:
        """Стоимость пластика на все партии."""
        return self.plastic_cost * self.batches

    @property
    def total_amortization_cost(self) -> float:
        """Амортизация принтера на все партии."""
        return self.amortization_cost * self.batches

    @property
    def total_electricity_cost(self) -> float:
        """Стоимость электричества на все партии."""
        return self.electricity_cost * self.batches

    @property
    def total_delivery_cost(self) -> float:
        """Стоимость доставки на все партии."""
        return self.delivery_cost * self.batches

    @property
    def total_other_costs(self) -> float:
        """Прочие расходы на все партии."""
        return self.other_costs * self.batches

    @property
    def total_batches_cost(self) -> float:
        """Себестоимость всех партий."""
        return self.total_cost * self.batches

    @property
    def total_plastic_grams(self) -> float:
        """Расход пластика на все партии."""
        return self.plastic_grams * self.batches

    @property
    def total_hours(self) -> float:
        """Время печати всех партий."""
        return self.hours * self.batches

    @property
    def unit_cost(self) -> float:
        """Себестоимость одной детали из партии."""
        if self.quantity <= 0:
            return self.total_cost
        return self.total_cost / self.quantity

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


@dataclass(frozen=True)
class DiscountResult:
    """Результат применения скидки к цене."""

    discount_amount: float = 0.0
    discount_percent: float = 0.0
    final_price: float = 0.0


def calculate(
    grams: float,
    hours: float,
    settings: Settings,
    quantity: int = 1,
    delivery_cost: float = 0.0,
    other_costs: float = 0.0,
    batches: int = 1,
) -> CostBreakdown:
    """Считает себестоимость печати.

    Себестоимость складывается из пластика (по весу расхода), амортизации
    принтера (₽/час), электричества (мощность в Вт × тариф ₽/кВт·ч × часы),
    а также доставки и прочих расходов в рублях. grams и hours задаются на
    одну деталь, quantity — сколько таких деталей в одной партии: расходы на
    печать умножаются на количество, а доставка и прочие расходы задаются на
    партию целиком и не умножаются на детали. batches — количество партий:
    поля CostBreakdown считаются для одной партии, а итоги по всем партиям
    доступны через total_batches_cost, total_quantity и другие свойства.
    """
    grams = max(0.0, float(grams))
    hours = max(0.0, float(hours))
    quantity = max(1, int(round(float(quantity))))
    batches = max(1, int(round(float(batches))))
    delivery_cost = max(0.0, float(delivery_cost))
    other_costs = max(0.0, float(other_costs))

    plastic_cost = grams * settings.plastic_price_per_gram() * quantity
    amortization_cost = max(0.0, settings.printer_amortization_hour) * hours * quantity
    electricity_cost = settings.electricity_cost_per_hour() * hours * quantity
    total_cost = (
        plastic_cost
        + amortization_cost
        + electricity_cost
        + delivery_cost
        + other_costs
    )

    return CostBreakdown(
        plastic_cost=plastic_cost,
        amortization_cost=amortization_cost,
        electricity_cost=electricity_cost,
        total_cost=total_cost,
        plastic_grams=grams * quantity,
        hours=hours * quantity,
        quantity=quantity,
        batches=batches,
        delivery_cost=delivery_cost,
        other_costs=other_costs,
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


def apply_discount(
    price: float,
    value: float,
    mode: str = MARKUP_PERCENT,
) -> DiscountResult:
    """Снижает цену на скидку в процентах или в рублях.

    В режиме MARKUP_PERCENT скидка задана в процентах и ограничена 100 %.
    В режиме MARKUP_CURRENCY — в рублях и не больше цены: итог не уходит
    в минус. В результате discount_percent — всегда фактический процент.
    """
    price = max(0.0, float(price))
    value = float(value)

    if mode == MARKUP_CURRENCY:
        discount_amount = min(price, max(0.0, value))
        percent = (discount_amount / price * 100.0) if price > 0 else 0.0
    elif mode == MARKUP_PERCENT:
        percent = max(0.0, min(100.0, value))
        discount_amount = price * percent / 100.0
    else:
        raise ValueError(f"Неизвестный режим скидки: {mode!r}")

    return DiscountResult(
        discount_amount=discount_amount,
        discount_percent=percent,
        final_price=price - discount_amount,
    )


def margin_percent(cost: float, price: float) -> float:
    """Рентабельность: доля прибыли в цене для клиента, в процентах."""
    price = max(0.0, float(price))
    if price <= 0:
        return 0.0
    return (price - max(0.0, float(cost))) / price * 100.0


def profit_amount(cost: float, price: float) -> float:
    """Прибыль в рублях: цена минус себестоимость.

    Прибыль может быть отрицательной, если скидка опустила цену ниже
    себестоимости.
    """
    return max(0.0, float(price)) - max(0.0, float(cost))


_TOKEN_PATTERN = re.compile(r"\s*(\d+(?:\.\d+)?|[+\-*/xX()%])")


def _tokenize(expression: str) -> list[str]:
    """Разбивает строку выражения на числа, операторы и скобки."""
    tokens: list[str] = []
    position = 0
    text = expression.strip()
    while position < len(text):
        match = _TOKEN_PATTERN.match(text, position)
        if match is None:
            if not text[position:].strip():
                break
            raise ValueError(f"Неожиданный символ: {text[position]!r}")
        tokens.append(match.group(1))
        position = match.end()
    return tokens


class _ExpressionParser:
    """Рекурсивный спуск: сумма → произведение → степень/число.

    Флаг «процент» возвращается вместе со значением: так «200 + 10%»
    считается как 220, а не как 200,1.
    """

    def __init__(self, tokens: list[str]) -> None:
        self._tokens = tokens
        self._position = 0

    def parse(self) -> float:
        if not self._tokens:
            return 0.0
        value = self._parse_sum()
        if self._position != len(self._tokens):
            raise ValueError("Выражение не закончилось правильно")
        return value

    def _peek(self) -> str | None:
        if self._position < len(self._tokens):
            return self._tokens[self._position]
        return None

    def _take(self) -> str | None:
        token = self._peek()
        if token is not None:
            self._position += 1
        return token

    def _parse_sum(self) -> float:
        value, is_percent = self._parse_product()
        if is_percent:
            value /= 100.0
        while True:
            operator = self._peek()
            if operator not in ("+", "-"):
                break
            self._position += 1
            right, right_percent = self._parse_product()
            if right_percent:
                # «200 + 10%» — процент от значения слева от оператора.
                right = value * right / 100.0
            value = value + right if operator == "+" else value - right
        return value

    def _parse_product(self) -> tuple[float, bool]:
        value, is_percent = self._parse_factor()
        while True:
            operator = self._peek()
            if operator not in ("*", "/"):
                break
            self._position += 1
            if is_percent:
                value /= 100.0
                is_percent = False
            right, right_percent = self._parse_factor()
            if right_percent:
                right /= 100.0
            if operator == "*":
                value = value * right
            else:
                if right == 0:
                    raise ZeroDivisionError("Деление на ноль")
                value = value / right
        return value, is_percent

    def _parse_factor(self) -> tuple[float, bool]:
        token = self._take()
        if token is None:
            raise ValueError("Не хватает числа в выражении")
        if token == "(":
            value = self._parse_sum()
            closing = self._take()
            if closing != ")":
                raise ValueError("Не хватает закрывающей скобки")
        elif token in ("+", "-"):
            value, inner_percent = self._parse_factor()
            value = -value if token == "-" else value
            if not inner_percent and self._peek() == "%":
                self._take()
                return value, True
            return value, inner_percent
        elif token in ("*", "/", "%"):
            raise ValueError("Не хватает числа в выражении")
        else:
            value = float(token)

        if self._peek() == "%":
            self._take()
            return value, True
        return value, False


def evaluate_expression(expression: str) -> float:
    """Вычисляет выражение: числа, + − × ÷, скобки и проценты.

    Примеры: «(2+3)*4» → 20, «200+10%» → 220, «200*10%» → 20.
    """
    # Кнопки калькулятора шлют Unicode-символы: ×, ÷, − — приводим к ASCII.
    normalized = expression.replace("×", "*").replace("÷", "/").replace("−", "-")
    tokens = _tokenize(normalized)
    return _ExpressionParser(tokens).parse()


def estimate_hourly_price(settings: Settings, hours: float = 1.0) -> float:
    """Стоимость часа печати с учётом пластика (по скорости печати)."""
    speed = max(0.0, settings.print_speed_grams_per_hour)
    plastic_per_hour = speed * settings.plastic_price_per_gram()
    return plastic_per_hour + settings.hourly_overhead() * max(0.0, hours)


def estimate_print_hours(grams: float, settings: Settings) -> float | None:
    """Оценка времени печати по весу и средней скорости расхода пластика.

    Возвращает ``None``, если данных недостаточно: вес или скорость не заданы.
    """
    grams = max(0.0, grams)
    speed = max(0.0, settings.print_speed_grams_per_hour)
    if grams <= 0 or speed <= 0:
        return None
    return grams / speed