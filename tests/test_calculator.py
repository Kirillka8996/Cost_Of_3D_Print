"""Тесты расчётной логики и форматирования."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from costcalc.calculator import (
    apply_discount,
    apply_markup,
    calculate,
    estimate_hourly_price,
    estimate_print_hours,
    evaluate_expression,
    margin_percent,
    profit_amount,
)
from costcalc.format import hours_text, money, percent, price_per_gram_text
from costcalc.models import MARKUP_CURRENCY, MARKUP_PERCENT, Settings, parse_number


class ParseNumberTests(unittest.TestCase):
    def test_plain_numbers(self):
        self.assertEqual(parse_number("12.5"), 12.5)
        self.assertEqual(parse_number("0"), 0.0)
        self.assertEqual(parse_number(""), 0.0)
        self.assertEqual(parse_number(None), 0.0)
        self.assertEqual(parse_number("abc"), 0.0)

    def test_russian_formats(self):
        self.assertEqual(parse_number("12,5"), 12.5)
        self.assertEqual(parse_number("1 234,50"), 1234.5)
        self.assertEqual(parse_number("1\u00a0234,5"), 1234.5)
        self.assertEqual(parse_number("-7,25"), -7.25)


class CalculateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = Settings(
            plastic_spool_price=1500.0,
            plastic_spool_weight=1000.0,
            printer_amortization_hour=120.0,
            printer_power_watts=250.0,
            electricity_tariff_kwh=6.0,
        )

    def test_plastic_cost_per_gram(self):
        self.assertAlmostEqual(self.settings.plastic_price_per_gram(), 1.5)

    def test_breakdown(self):
        result = calculate(grams=120.0, hours=2.5, settings=self.settings)

        self.assertAlmostEqual(result.plastic_cost, 180.0)
        self.assertAlmostEqual(result.amortization_cost, 300.0)
        self.assertAlmostEqual(result.electricity_cost, 3.75)
        self.assertAlmostEqual(result.total_cost, 483.75)
        self.assertAlmostEqual(result.cost_per_gram, 483.75 / 120.0)
        self.assertAlmostEqual(result.cost_per_hour, 193.5)

    def test_zero_inputs(self):
        result = calculate(grams=0.0, hours=0.0, settings=self.settings)
        self.assertEqual(result.total_cost, 0.0)
        self.assertEqual(result.cost_per_gram, 0.0)
        self.assertEqual(result.cost_per_hour, 0.0)

    def test_negative_inputs_are_clamped(self):
        result = calculate(grams=-10.0, hours=-2.0, settings=self.settings)
        self.assertEqual(result.total_cost, 0.0)

    def test_electricity_only_when_power_positive(self):
        settings = Settings(printer_power_watts=0.0, printer_amortization_hour=0.0)
        self.assertEqual(calculate(50.0, 10.0, settings).total_cost, 50.0 * 1.5)

    def test_quantity_multiplies_costs(self):
        result = calculate(grams=120.0, hours=2.5, settings=self.settings, quantity=3)

        self.assertEqual(result.quantity, 3)
        self.assertAlmostEqual(result.plastic_cost, 540.0)
        self.assertAlmostEqual(result.amortization_cost, 900.0)
        self.assertAlmostEqual(result.electricity_cost, 11.25)
        self.assertAlmostEqual(result.total_cost, 1451.25)
        self.assertAlmostEqual(result.unit_cost, 483.75)
        self.assertAlmostEqual(result.plastic_grams, 360.0)
        self.assertAlmostEqual(result.hours, 7.5)
        # цена за грамм и за час не зависят от размера партии
        self.assertAlmostEqual(result.cost_per_gram, 483.75 / 120.0)
        self.assertAlmostEqual(result.cost_per_hour, 193.5)

    def test_quantity_is_at_least_one(self):
        self.assertEqual(calculate(10.0, 1.0, self.settings, quantity=0).quantity, 1)
        self.assertEqual(calculate(10.0, 1.0, self.settings, quantity=-5).quantity, 1)
        self.assertEqual(calculate(10.0, 1.0, self.settings, quantity=2.6).quantity, 3)

    def test_delivery_and_other_costs_add_to_total(self):
        result = calculate(
            grams=120.0,
            hours=2.5,
            settings=self.settings,
            delivery_cost=300.0,
            other_costs=100.0,
        )

        self.assertAlmostEqual(result.delivery_cost, 300.0)
        self.assertAlmostEqual(result.other_costs, 100.0)
        self.assertAlmostEqual(result.total_cost, 883.75)
        self.assertAlmostEqual(result.cost_per_gram, 883.75 / 120.0)
        self.assertAlmostEqual(result.cost_per_hour, 883.75 / 2.5)

    def test_delivery_and_other_are_per_batch(self):
        result = calculate(
            grams=120.0,
            hours=2.5,
            settings=self.settings,
            quantity=3,
            delivery_cost=300.0,
            other_costs=100.0,
        )

        self.assertAlmostEqual(result.delivery_cost, 300.0)
        self.assertAlmostEqual(result.other_costs, 100.0)
        self.assertAlmostEqual(result.total_cost, 1451.25 + 400.0)
        self.assertAlmostEqual(result.unit_cost, (1451.25 + 400.0) / 3)

        clamped = calculate(
            120.0, 2.5, self.settings, delivery_cost=-50.0, other_costs=-10.0
        )
        self.assertEqual(clamped.delivery_cost, 0.0)
        self.assertEqual(clamped.other_costs, 0.0)
        self.assertAlmostEqual(clamped.total_cost, 483.75)

    def test_batches_multiply_costs_and_totals(self):
        result = calculate(
            grams=120.0,
            hours=2.5,
            settings=self.settings,
            quantity=2,
            delivery_cost=300.0,
            other_costs=100.0,
            batches=3,
        )

        self.assertEqual(result.batches, 3)
        # одна партия: 360 пластик + 600 амортизация + 7,5 электричество + 400 расходы
        self.assertAlmostEqual(result.total_cost, 1367.5)
        self.assertAlmostEqual(result.total_plastic_cost, 1080.0)
        self.assertAlmostEqual(result.total_amortization_cost, 1800.0)
        self.assertAlmostEqual(result.total_electricity_cost, 22.5)
        self.assertAlmostEqual(result.total_delivery_cost, 900.0)
        self.assertAlmostEqual(result.total_other_costs, 300.0)
        self.assertAlmostEqual(result.total_batches_cost, 4102.5)
        self.assertEqual(result.total_quantity, 6)
        self.assertAlmostEqual(result.total_plastic_grams, 720.0)
        self.assertAlmostEqual(result.total_hours, 15.0)
        self.assertAlmostEqual(result.unit_cost, 683.75)
        self.assertAlmostEqual(result.cost_per_gram, 1367.5 / 240.0)
        self.assertAlmostEqual(result.cost_per_hour, 1367.5 / 5.0)

    def test_batches_are_at_least_one(self):
        self.assertEqual(calculate(10.0, 1.0, self.settings, batches=0).batches, 1)
        self.assertEqual(calculate(10.0, 1.0, self.settings, batches=-5).batches, 1)
        self.assertEqual(calculate(10.0, 1.0, self.settings, batches=2.6).batches, 3)


class MarkupTests(unittest.TestCase):
    def test_percent_markup(self):
        result = apply_markup(1000.0, 30.0, MARKUP_PERCENT, grams=100.0)
        self.assertAlmostEqual(result.markup_amount, 300.0)
        self.assertAlmostEqual(result.final_price, 1300.0)
        self.assertAlmostEqual(result.markup_percent, 30.0)
        self.assertAlmostEqual(result.margin, 300.0 / 1300.0 * 100.0)
        self.assertAlmostEqual(result.price_per_gram, 13.0)

    def test_currency_markup(self):
        result = apply_markup(483.75, 250.0, MARKUP_CURRENCY, grams=120.0)
        self.assertAlmostEqual(result.markup_amount, 250.0)
        self.assertAlmostEqual(result.final_price, 733.75)

    def test_zero_markup_equals_cost(self):
        result = apply_markup(500.0, 0.0, MARKUP_PERCENT)
        self.assertAlmostEqual(result.final_price, 500.0)
        self.assertEqual(result.markup_percent, 0.0)

    def test_unknown_mode(self):
        with self.assertRaises(ValueError):
            apply_markup(100.0, 10.0, "nonsense")


class DiscountTests(unittest.TestCase):
    def test_discount_reduces_price(self):
        result = apply_discount(1000.0, 10.0)
        self.assertAlmostEqual(result.discount_amount, 100.0)
        self.assertAlmostEqual(result.final_price, 900.0)
        self.assertAlmostEqual(result.discount_percent, 10.0)

    def test_zero_and_negative_discount(self):
        self.assertAlmostEqual(apply_discount(500.0, 0.0).final_price, 500.0)
        self.assertAlmostEqual(apply_discount(500.0, -20.0).final_price, 500.0)

    def test_discount_cannot_exceed_price(self):
        result = apply_discount(500.0, 150.0)
        self.assertAlmostEqual(result.discount_amount, 500.0)
        self.assertAlmostEqual(result.final_price, 0.0)
        self.assertAlmostEqual(result.discount_percent, 100.0)

    def test_currency_discount(self):
        result = apply_discount(1000.0, 150.0, MARKUP_CURRENCY)

        self.assertAlmostEqual(result.discount_amount, 150.0)
        self.assertAlmostEqual(result.final_price, 850.0)
        self.assertAlmostEqual(result.discount_percent, 15.0)
        # отрицательная скидка в рублях не увеличивает цену
        self.assertAlmostEqual(
            apply_discount(1000.0, -100.0, MARKUP_CURRENCY).final_price, 1000.0
        )

    def test_currency_discount_cannot_exceed_price(self):
        result = apply_discount(500.0, 800.0, MARKUP_CURRENCY)

        self.assertAlmostEqual(result.discount_amount, 500.0)
        self.assertAlmostEqual(result.final_price, 0.0)
        self.assertAlmostEqual(result.discount_percent, 100.0)

    def test_unknown_discount_mode(self):
        with self.assertRaises(ValueError):
            apply_discount(500.0, 10.0, "nonsense")

    def test_margin_percent(self):
        self.assertAlmostEqual(margin_percent(500.0, 900.0), 400.0 / 900.0 * 100.0)
        self.assertAlmostEqual(margin_percent(500.0, 500.0), 0.0)
        self.assertEqual(margin_percent(500.0, 0.0), 0.0)

    def test_profit_amount(self):
        self.assertAlmostEqual(profit_amount(483.75, 628.875), 145.125)
        self.assertAlmostEqual(profit_amount(500.0, 400.0), -100.0)
        self.assertAlmostEqual(profit_amount(0.0, 250.0), 250.0)
        self.assertAlmostEqual(profit_amount(250.0, 0.0), -250.0)


class SettingsTests(unittest.TestCase):
    def test_amortization_from_lifetime(self):
        settings = Settings(printer_price=180_000.0, printer_lifetime_hours=2000.0)
        self.assertAlmostEqual(settings.amortization_from_lifetime(), 90.0)

    def test_amortization_requires_both_values(self):
        self.assertEqual(Settings(printer_price=180_000.0).amortization_from_lifetime(), 0.0)
        self.assertEqual(Settings(printer_lifetime_hours=2000.0).amortization_from_lifetime(), 0.0)

    def test_from_mapping_ignores_unknown_and_clamps(self):
        settings = Settings.from_mapping(
            {"plastic_spool_price": "1 200,50", "theme": "weird", "junk": 1, "printer_price": -5}
        )
        self.assertAlmostEqual(settings.plastic_spool_price, 1200.5)
        self.assertEqual(settings.theme, "dark")
        self.assertEqual(settings.printer_price, 0.0)

    def test_hourly_overhead(self):
        settings = Settings(printer_amortization_hour=120.0, printer_power_watts=250.0, electricity_tariff_kwh=6.0)
        self.assertAlmostEqual(settings.electricity_cost_per_hour(), 1.5)
        self.assertAlmostEqual(settings.hourly_overhead(), 121.5)
        self.assertAlmostEqual(estimate_hourly_price(settings), 20.0 * 1.5 + 121.5)


class EstimatePrintHoursTests(unittest.TestCase):
    def test_uses_grams_and_speed(self):
        settings = Settings(print_speed_grams_per_hour=20.0)
        self.assertAlmostEqual(estimate_print_hours(50.0, settings), 2.5)
        self.assertAlmostEqual(estimate_print_hours(10.0, settings), 0.5)

    def test_returns_none_without_data(self):
        settings = Settings(print_speed_grams_per_hour=20.0)
        self.assertIsNone(estimate_print_hours(0.0, settings))
        self.assertIsNone(estimate_print_hours(-5.0, settings))
        self.assertIsNone(estimate_print_hours(50.0, Settings(print_speed_grams_per_hour=0.0)))

    def test_custom_speed(self):
        settings = Settings(print_speed_grams_per_hour=12.5)
        self.assertAlmostEqual(estimate_print_hours(25.0, settings), 2.0)


class FormatTests(unittest.TestCase):
    def test_money(self):
        self.assertEqual(money(0), "0,00\u00a0₽")
        self.assertEqual(money(1234.5), "1\u00a0234,50\u00a0₽")
        self.assertEqual(money(1234.5, 0), "1\u00a0235\u00a0₽")
        self.assertEqual(money(-12.0), "-12,00\u00a0₽")
        self.assertEqual(money(-0.004), "0,00\u00a0₽")
        self.assertEqual(money(2.675, 2), "2,68\u00a0₽")

    def test_percent(self):
        self.assertEqual(percent(30.0), "30,0%")
        self.assertEqual(percent(1234.56), "1\u00a0234,6%")
        self.assertEqual(percent(30.0, 0), "30%")

    def test_hours(self):
        self.assertEqual(hours_text(2.0), "2\u00a0ч")
        self.assertEqual(hours_text(2.5), "2,5\u00a0ч")
        self.assertEqual(hours_text(0.75), "0,75\u00a0ч")

    def test_price_per_gram(self):
        self.assertEqual(price_per_gram_text(0), "—")
        self.assertEqual(price_per_gram_text(13.0), "13,00\u00a0₽ / \u00a0г")


class EvaluateExpressionTests(unittest.TestCase):
    def test_plain_arithmetic(self):
        self.assertAlmostEqual(evaluate_expression("2+3*4"), 14.0)
        self.assertAlmostEqual(evaluate_expression("10-2*3"), 4.0)

    def test_parentheses(self):
        self.assertAlmostEqual(evaluate_expression("(2+3)*4"), 20.0)
        self.assertAlmostEqual(evaluate_expression("2*(3+4)-5"), 9.0)

    def test_division(self):
        self.assertAlmostEqual(evaluate_expression("10/2-3"), 2.0)

    def test_unicode_operators(self):
        self.assertAlmostEqual(evaluate_expression("2+3×4"), 14.0)
        self.assertAlmostEqual(evaluate_expression("10÷2−3"), 2.0)

    def test_percent(self):
        self.assertAlmostEqual(evaluate_expression("10%"), 0.1)
        self.assertAlmostEqual(evaluate_expression("200+10%"), 220.0)
        self.assertAlmostEqual(evaluate_expression("200-10%"), 180.0)
        self.assertAlmostEqual(evaluate_expression("200*10%"), 20.0)
        self.assertAlmostEqual(evaluate_expression("200/10%"), 2000.0)
        self.assertAlmostEqual(evaluate_expression("(2+3)%"), 0.05)
        self.assertAlmostEqual(evaluate_expression("100+10%+10%"), 121.0)

    def test_unbalanced_expression_raises(self):
        with self.assertRaises(ValueError):
            evaluate_expression("(2+3")

    def test_division_by_zero_raises(self):
        with self.assertRaises(ZeroDivisionError):
            evaluate_expression("5/0")


if __name__ == "__main__":
    unittest.main()