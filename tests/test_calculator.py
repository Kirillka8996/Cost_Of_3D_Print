"""Тесты расчётной логики и форматирования."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from costcalc.calculator import (
    apply_markup,
    calculate,
    estimate_hourly_price,
    evaluate_expression,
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
        self.assertEqual(hours_text(2.5), "2,50\u00a0ч")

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