"""Тесты экспорта расчёта детали в CSV и PDF."""

from __future__ import annotations

import csv
import io
import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication  # noqa: E402

from costcalc.export import (  # noqa: E402
    CalcReport,
    report_csv,
    report_html,
    report_sections,
    suggested_filename,
    write_report,
)
from costcalc.format import NBSP, money, percent  # noqa: E402
from costcalc.models import MARKUP_CURRENCY, MARKUP_PERCENT, Settings  # noqa: E402


def _app() -> QApplication:
    instance = QApplication.instance()
    return instance if isinstance(instance, QApplication) else QApplication([])


class ReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = Settings(
            plastic_spool_price=1500.0,
            plastic_spool_weight=1000.0,
            printer_amortization_hour=120.0,
            printer_power_watts=250.0,
            electricity_tariff_kwh=6.0,
            print_speed_grams_per_hour=20.0,
        )
        self.created = datetime(2026, 12, 6, 14, 35)

    def make_report(self, **overrides) -> CalcReport:
        values = {
            "grams": 120.0,
            "hours": 2.5,
            "quantity": 1,
            "batches": 1,
            "markup_value": 30.0,
            "markup_mode": MARKUP_PERCENT,
            "discount_value": 0.0,
            "discount_mode": MARKUP_PERCENT,
            "delivery_cost": 0.0,
            "other_costs": 0.0,
            "settings": self.settings,
            "created": self.created,
        }
        values.update(overrides)
        return CalcReport(**values)

    @staticmethod
    def rows(report: CalcReport) -> dict[str, object]:
        return {
            item.label: item
            for section in report_sections(report)
            for item in section.rows
        }

    def test_report_totals_match_calculator(self):
        report = self.make_report()
        rows = self.rows(report)

        self.assertAlmostEqual(report.breakdown.total_cost, 483.75)
        self.assertEqual(rows["Итого себестоимость"].display, money(483.75))
        self.assertEqual(rows["Итого себестоимость"].csv_value, "483,75")
        self.assertEqual(rows["Наценка в рублях"].csv_value, "145,13")
        self.assertEqual(rows["Итоговая цена"].csv_value, "628,88")
        self.assertEqual(rows["Цена за грамм"].csv_value, "5,24")
        self.assertEqual(rows["Цена за грамм"].display, money(628.875 / 120) + "/г")

    def test_quantity_scales_batch_and_unit_values(self):
        report = self.make_report(quantity=3)
        rows = self.rows(report)

        self.assertAlmostEqual(report.breakdown.total_cost, 1451.25)
        self.assertAlmostEqual(report.unit_price, 628.875)
        self.assertEqual(rows["Итого себестоимость"].csv_value, "1451,25")
        self.assertEqual(rows["Себестоимость детали"].csv_value, "483,75")
        self.assertEqual(rows["Цена за деталь"].csv_value, "628,88")
        self.assertTrue(
            any(label.startswith("Итоговая цена за 3") for label in rows)
        )
        self.assertEqual(rows["Пластик на партию"].csv_value, "360")

    def test_currency_markup_and_discount(self):
        report = self.make_report(
            markup_value=250.0,
            markup_mode=MARKUP_CURRENCY,
            discount_value=10.0,
        )
        rows = self.rows(report)

        self.assertEqual(rows["Режим наценки"].display, "в рублях")
        self.assertEqual(rows["Наценка"].display, money(250.0))
        self.assertEqual(rows["Наценка"].unit, "₽")
        self.assertEqual(rows["Итоговая цена"].csv_value, "660,38")
        self.assertEqual(rows["Режим скидки"].display, "в процентах")
        self.assertEqual(rows["Скидка"].display, percent(10.0))
        self.assertEqual(rows["Скидка, %"].display, percent(10.0))
        self.assertEqual(rows["Сумма скидки"].csv_value, "73,38")
        self.assertEqual(rows["Цена за деталь"].csv_value, "660,38")

    def test_discount_is_clamped(self):
        report = self.make_report(discount_value=150.0)

        self.assertEqual(report.discount.discount_percent, 100.0)
        self.assertAlmostEqual(report.discount.final_price, 0.0)

    def test_delivery_and_other_costs_in_report(self):
        report = self.make_report(delivery_cost=300.0, other_costs=100.0)
        rows = self.rows(report)

        self.assertAlmostEqual(report.breakdown.total_cost, 883.75)
        self.assertEqual(rows["Доставка"].csv_value, "300,00")
        self.assertEqual(rows["Доставка"].display, money(300.0))
        self.assertEqual(rows["Прочие расходы"].csv_value, "100,00")
        self.assertEqual(rows["Итого себестоимость"].csv_value, "883,75")
        self.assertEqual(rows["Итоговая цена"].csv_value, "1148,88")

    def test_currency_discount_in_report(self):
        report = self.make_report(
            discount_value=100.0,
            discount_mode=MARKUP_CURRENCY,
        )
        rows = self.rows(report)

        self.assertEqual(rows["Режим скидки"].display, "в рублях")
        self.assertEqual(rows["Скидка"].display, money(100.0))
        self.assertEqual(rows["Скидка"].unit, "₽")
        self.assertEqual(rows["Скидка, %"].csv_value, "15,9")
        self.assertEqual(rows["Сумма скидки"].csv_value, "100,00")
        self.assertEqual(rows["Итоговая цена"].csv_value, "528,88")

    def test_currency_discount_is_clamped_to_price(self):
        report = self.make_report(
            discount_value=1000.0,
            discount_mode=MARKUP_CURRENCY,
        )
        rows = self.rows(report)

        self.assertAlmostEqual(report.discount.discount_amount, 628.875)
        self.assertAlmostEqual(report.discount.final_price, 0.0)
        self.assertEqual(rows["Скидка, %"].csv_value, "100,0")
        self.assertEqual(rows["Сумма скидки"].csv_value, "628,88")
        self.assertEqual(rows["Итоговая цена"].csv_value, "0,00")

    def test_unknown_discount_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            self.make_report(discount_mode="unknown")

    def test_revenue_and_profit_for_single_batch(self):
        report = self.make_report()
        rows = self.rows(report)

        self.assertAlmostEqual(report.total_revenue, 628.875)
        self.assertAlmostEqual(report.total_cost, 483.75)
        self.assertAlmostEqual(report.profit, 145.125)
        self.assertEqual(rows["Выручка"].csv_value, "628,88")
        self.assertEqual(rows["Заработок"].csv_value, "145,13")
        self.assertEqual(rows["Количество партий"].csv_value, "1")

    def test_batches_multiply_totals_and_report_rows(self):
        report = self.make_report(
            quantity=2,
            batches=3,
            delivery_cost=300.0,
            other_costs=100.0,
        )
        rows = self.rows(report)

        self.assertAlmostEqual(report.breakdown.total_cost, 1367.5)
        self.assertAlmostEqual(report.total_cost, 4102.5)
        self.assertAlmostEqual(report.discount.final_price, 1777.75)
        self.assertAlmostEqual(report.total_revenue, 5333.25)
        self.assertAlmostEqual(report.profit, 1230.75)

        self.assertEqual(rows["Количество деталей в партии"].csv_value, "2")
        self.assertEqual(rows["Количество партий"].csv_value, "3")
        self.assertEqual(rows["Всего деталей"].csv_value, "6")
        self.assertEqual(rows["Пластик на все партии"].csv_value, "720")
        self.assertEqual(rows["Время печати на все партии"].csv_value, "15")
        self.assertEqual(rows["Пластик"].csv_value, "1080,00")
        self.assertEqual(rows["Амортизация принтера"].csv_value, "1800,00")
        self.assertEqual(rows["Электричество"].csv_value, "22,50")
        self.assertEqual(rows["Доставка"].csv_value, "900,00")
        self.assertEqual(rows["Прочие расходы"].csv_value, "300,00")
        self.assertEqual(rows["Итого себестоимость за все партии"].csv_value, "4102,50")
        self.assertNotIn("Себестоимость всех партий", rows)
        self.assertNotIn("Итого себестоимость за партию", rows)
        self.assertEqual(rows["Наценка в рублях"].csv_value, "1230,75")
        price_label = "Итоговая цена за все партии"
        self.assertEqual(rows[price_label].csv_value, "5333,25")
        self.assertEqual(rows["Выручка"].csv_value, "5333,25")
        self.assertEqual(rows["Заработок"].csv_value, "1230,75")
        self.assertEqual(rows["Цена за деталь"].csv_value, "888,88")
        self.assertEqual(rows["Цена за грамм"].csv_value, "7,41")

    def test_batches_multiply_currency_markup_and_discount(self):
        report = self.make_report(
            batches=2,
            markup_value=100.0,
            markup_mode=MARKUP_CURRENCY,
            discount_value=100.0,
            discount_mode=MARKUP_CURRENCY,
        )
        rows = self.rows(report)

        self.assertAlmostEqual(report.total_cost, 967.5)
        self.assertAlmostEqual(report.total_markup, 200.0)
        self.assertAlmostEqual(report.total_discount, 200.0)
        self.assertAlmostEqual(report.total_revenue, 967.5)
        self.assertAlmostEqual(report.profit, 0.0)
        self.assertEqual(rows["Наценка"].csv_value, "100,00")
        self.assertEqual(rows["Наценка в рублях"].csv_value, "200,00")
        self.assertEqual(rows["Скидка"].csv_value, "100,00")
        self.assertEqual(rows["Сумма скидки"].csv_value, "200,00")
        self.assertEqual(rows["Итоговая цена за все партии"].csv_value, "967,50")
        self.assertEqual(rows["Выручка"].csv_value, "967,50")
        self.assertEqual(rows["Заработок"].csv_value, "0,00")

    def test_profit_can_be_negative_with_discount(self):
        report = self.make_report(discount_value=50.0)
        rows = self.rows(report)

        self.assertLess(report.profit, 0.0)
        self.assertTrue(rows["Заработок"].csv_value.startswith("-"))

    def test_batches_are_clamped(self):
        self.assertEqual(self.make_report(batches=0).batches, 1)
        self.assertEqual(self.make_report(batches=-5).batches, 1)
        self.assertEqual(self.make_report(batches=2.6).batches, 3)

    def test_has_data_requires_plastic(self):
        self.assertTrue(self.make_report().has_data)
        self.assertFalse(self.make_report(grams=0.0).has_data)
        self.assertFalse(self.make_report(grams=0.0, hours=2.0).has_data)

    def test_unknown_markup_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            self.make_report(markup_mode="unknown")

    def test_report_contains_all_sections(self):
        sections = report_sections(self.make_report())
        self.assertEqual(
            [section.title for section in sections],
            ["Исходные данные", "Параметры из настроек", "Себестоимость", "Цена для клиента"],
        )
        labels = {item.label for section in sections for item in section.rows}
        self.assertIn("Время печати на деталь", labels)
        self.assertIn("Средний расход пластика", labels)
        self.assertIn("Доставка", labels)
        self.assertIn("Прочие расходы", labels)
        self.assertIn("Режим скидки", labels)
        self.assertIn("Количество партий", labels)
        self.assertIn("Выручка", labels)
        self.assertIn("Заработок", labels)
        self.assertIn("Рентабельность", labels)
        self.assertNotIn("Себестоимость детали", labels)

    def test_csv_structure_and_bom(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "отчёт.csv"
            write_report(target, self.make_report())

            raw = target.read_bytes()
            self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
            text = raw.decode("utf-8-sig")
            rows = list(csv.reader(io.StringIO(text), delimiter=";"))

        self.assertEqual(rows[0], ["Раздел", "Показатель", "Значение", "Единица"])
        self.assertEqual(rows[1][0], "Исходные данные")
        self.assertEqual(rows[1][1], "Дата")
        self.assertEqual(rows[1][2], "06.12.2026 14:35")
        self.assertIn(["Себестоимость", "Итого себестоимость", "483,75", "₽"], rows)
        self.assertNotIn("\u00a0", text, "в CSV не должно быть неразрывных пробелов")

    def test_csv_uses_crlf_and_comma_decimals(self):
        text = report_csv(self.make_report())
        self.assertIn("\r\n", text)
        self.assertNotIn("483.75", text)
        self.assertIn("483,75", text)

    def test_markup_mode_is_localized(self):
        percent_report = self.make_report()
        currency_report = self.make_report(
            markup_value=100.0, markup_mode=MARKUP_CURRENCY
        )

        self.assertEqual(self.rows(percent_report)["Режим наценки"].display, "в процентах")
        self.assertEqual(self.rows(currency_report)["Режим наценки"].display, "в рублях")

    def test_suggested_filename(self):
        report = self.make_report()
        self.assertEqual(
            suggested_filename(report), "Расчёт детали 2026-12-06.pdf"
        )
        self.assertEqual(
            suggested_filename(report, "csv"), "Расчёт детали 2026-12-06.csv"
        )

    def test_html_contains_title_and_totals(self):
        html = report_html(self.make_report())
        self.assertIn("Расчёт детали", html)
        self.assertIn("Итого себестоимость", html)
        self.assertIn("Cost of Print", html)
        self.assertIn("483,75", html)

    def test_write_report_rejects_unknown_suffix(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                write_report(Path(tmp) / "отчёт.xlsx", self.make_report())

    def test_write_pdf(self):
        _app()
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "отчёт.pdf"
            write_report(target, self.make_report())

            data = target.read_bytes()

        self.assertTrue(data.startswith(b"%PDF"))
        self.assertGreater(len(data), 1000)

    def test_write_pdf_reports_unwritable_path(self):
        _app()
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "нет-папки" / "отчёт.pdf"
            with self.assertRaises(OSError):
                write_report(target, self.make_report())


if __name__ == "__main__":
    unittest.main(verbosity=2)
