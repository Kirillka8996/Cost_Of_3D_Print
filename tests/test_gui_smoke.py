"""Дымовой тест GUI: расчёт, темы, сохранение. Запуск — offscreen."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QAbstractAnimation, QPoint, QRect, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QWidget  # noqa: E402

from costcalc.db import SettingsStore  # noqa: E402
from costcalc.format import money, percent  # noqa: E402
from costcalc.main_window import (  # noqa: E402
    MIN_WINDOW_WIDTH,
    THEME_ANIMATION_MS,
    MainWindow,
)
from costcalc.models import THEME_DARK, THEME_LIGHT, Settings  # noqa: E402
from costcalc.responsive import MAX_CONTENT_WIDTH  # noqa: E402

SHOT_DIR = Path(tempfile.gettempdir()) / "costofprint-shots"


def _app() -> QApplication:
    instance = QApplication.instance()
    return instance if isinstance(instance, QApplication) else QApplication([])


class _FakeScreen:
    """Минимальная замена QScreen для проверки fit_to_screen."""

    def __init__(self, width: int, height: int) -> None:
        self._geometry = QRect(0, 0, width, height)

    def availableGeometry(self) -> QRect:  # noqa: N802 - совместимость с Qt
        return self._geometry


def _parse_money(text: str) -> float:
    return float(text.replace("\u00a0", "").replace("₽", "").replace(" ", "").replace(",", "."))


class GuiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = _app()
        cls._tmp = tempfile.TemporaryDirectory()
        cls.store = SettingsStore(Path(cls._tmp.name) / "settings.db")
        cls.settings = Settings(
            plastic_spool_price=1500.0,
            plastic_spool_weight=1000.0,
            printer_amortization_hour=120.0,
            printer_power_watts=250.0,
            electricity_tariff_kwh=6.0,
        )
        cls.store.save_settings(cls.settings)
        cls.window = MainWindow(cls.app, cls.store, cls.settings)
        cls.window.resize(1180, 800)
        cls.window.show()
        cls.app.processEvents()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.store.close()
        cls._tmp.cleanup()

    def setUp(self) -> None:
        page = self.window.calc_page
        page.grams_field.setValue(120)
        page.hours_field.setValue(2)
        page.minutes_field.setValue(30)
        page.quantity_field.setValue(1)
        page.batches_field.setValue(1)
        page.delivery_field.setValue(0)
        page.other_field.setValue(0)
        page.markup_field.setValue(30)
        page.discount_field.setValue(0)
        page.markup_mode.setCurrentIndex(0)
        page.discount_mode.setCurrentIndex(0)
        self.app.processEvents()
        # сброс калькулятора между тестами, чтобы не мешали остаточные значения
        self.window.calculator_page._buttons["C"].click()
        self.app.processEvents()

    def test_cost_is_computed_automatically(self):
        page = self.window.calc_page
        self.assertEqual(page.grams(), 120)
        self.assertAlmostEqual(page.hours(), 2.5)
        self.assertEqual(page.total_value.text(), money(483.75))
        self.assertEqual(page.plastic_row.value.text(), money(180.0) + "\u00a0· " + money(1.5) + "/г")
        self.assertEqual(page.price_block.value.text(), money(628.88))

    def test_switch_markup_mode_to_currency(self):
        page = self.window.calc_page
        page.markup_mode.setCurrentIndex(1)
        page.markup_field.setValue(250)
        self.app.processEvents()
        self.assertEqual(page.markup_field.suffix(), "\u00a0₽")
        self.assertEqual(page.price_block.value.text(), money(733.75))
        page.markup_mode.setCurrentIndex(0)

    def test_quantity_multiplies_the_whole_order(self):
        page = self.window.calc_page
        page.quantity_field.setValue(3)
        self.app.processEvents()

        self.assertEqual(page.quantity(), 3)
        self.assertEqual(page.total_value.text(), money(1451.25))
        self.assertIn("3", page.total_label.text())
        self.assertIn("483,75", page.cost_hint.text())  # себестоимость детали
        self.assertIn("3 шт", page.price_block.label.text())
        self.assertEqual(page.price_block.value.text(), money(1886.63))
        self.assertEqual(page.unit_price_row.value.text(), money(628.88))
        self.assertIn("3 шт", page.price_block.hint.text())
        self.assertIn("360", page.quantity_hint.text())  # вес всей партии

    def test_discount_reduces_the_price(self):
        page = self.window.calc_page
        page.discount_field.setValue(10)
        self.app.processEvents()

        # 628,875 ₽ − 10 % = 565,9875 ₽
        self.assertEqual(page.price_block.value.text(), money(565.99))
        self.assertEqual(page.discount_row.value.text(), money(62.89))
        self.assertEqual(page.unit_price_row.value.text(), money(565.99))
        self.assertIn("скидка", page.price_block.hint.text())

    def test_delivery_and_other_costs_are_added_per_order(self):
        page = self.window.calc_page
        page.delivery_field.setValue(300)
        page.other_field.setValue(100)
        self.app.processEvents()

        # 483,75 + 300 + 100 = 883,75 ₽; с наценкой 30 % — 1148,875 ₽
        self.assertEqual(page.delivery_row.value.text(), money(300.0))
        self.assertEqual(page.other_row.value.text(), money(100.0))
        self.assertEqual(page.total_value.text(), money(883.75))
        self.assertEqual(page.price_block.value.text(), money(1148.88))

        page.quantity_field.setValue(3)
        self.app.processEvents()
        # 1451,25 + 400 = 1851,25 ₽ — доставка и прочие не умножаются
        self.assertEqual(page.total_value.text(), money(1851.25))
        self.assertIn("617,08", page.cost_hint.text())

    def test_currency_discount_reduces_the_price(self):
        page = self.window.calc_page
        page.discount_mode.setCurrentIndex(1)
        page.discount_field.setValue(100)
        self.app.processEvents()

        self.assertEqual(page.discount_field.suffix(), "\u00a0₽")
        self.assertEqual(page.discount_row.label.text(), "Сумма скидки")
        self.assertEqual(page.discount_row.value.text(), money(100.0))
        self.assertEqual(page.price_block.value.text(), money(528.88))
        self.assertIn("15,9%", page.price_block.hint.text())

    def test_currency_discount_is_clamped_to_price(self):
        page = self.window.calc_page
        page.discount_mode.setCurrentIndex(1)
        page.discount_field.setValue(1000)
        self.app.processEvents()

        self.assertEqual(page.discount_row.value.text(), money(628.88))
        self.assertEqual(page.price_block.value.text(), money(0.0))
        self.assertIn("100,0%", page.price_block.hint.text())

    def test_quantity_and_discount_are_saved(self):
        page = self.window.calc_page
        page.quantity_field.setValue(4)
        page.batches_field.setValue(3)
        page.delivery_field.setValue(300)
        page.other_field.setValue(100)
        page.discount_mode.setCurrentIndex(1)
        page.discount_field.setValue(150)
        self.app.processEvents()

        state = self.store.load_state()["calc"]
        self.assertEqual(state["quantity"], 4)
        self.assertEqual(state["batches"], 3)
        self.assertEqual(state["delivery_cost"], 300)
        self.assertEqual(state["other_costs"], 100)
        self.assertEqual(state["discount_value"], 150)
        self.assertEqual(state["discount_mode"], "currency")

    def test_batches_show_total_revenue_and_profit(self):
        page = self.window.calc_page
        page.batches_field.setValue(3)
        self.app.processEvents()

        # одна партия: 483,75 ₽ себестоимость, 628,875 ₽ цена
        self.assertEqual(page.total_value.text(), money(1451.25))
        self.assertEqual(page.total_label.text(), "Итого себестоимость за все партии")
        self.assertEqual(page.price_block.label.text(), "Цена для клиента за все партии")
        self.assertEqual(page.price_block.value.text(), money(1886.63))
        self.assertEqual(page.plastic_row.value.text(), money(540.0) + "\u00a0· " + money(1.5) + "/г")
        self.assertEqual(page.printer_row.value.text(), money(900.0) + "\u00a0· " + money(120.0, 0) + "/ч")
        self.assertEqual(page.power_row.value.text(), money(11.25) + "\u00a0· " + money(1.5) + "/ч")
        self.assertEqual(page.markup_row.label.text(), "Наценка")
        self.assertEqual(page.markup_row.value.text(), money(435.38))
        self.assertEqual(page.markup_percent_row.value.text(), percent(30.0))
        self.assertEqual(page.discount_row.label.text(), "Сумма скидки")
        self.assertEqual(page.discount_row.value.text(), "—")
        self.assertEqual(page.revenue_row.label.text(), "Выручка")
        self.assertEqual(page.profit_row.label.text(), "Заработок")
        self.assertEqual(page.revenue_row.value.text(), money(1886.63))
        self.assertEqual(page.profit_row.value.text(), money(435.38))
        self.assertEqual(page.unit_price_row.value.text(), money(628.88))
        self.assertIn("3 шт", page.quantity_hint.text())
        self.assertIn("360", page.quantity_hint.text())
        self.assertNotIn("1\u00a0451,25", page.cost_hint.text())
        self.assertIn(money(1451.25), page.price_block.hint.text())
        self.assertIn(money(435.38), page.price_block.hint.text())

    def test_batches_multiply_delivery_and_other_costs(self):
        page = self.window.calc_page
        page.batches_field.setValue(3)
        page.delivery_field.setValue(300)
        page.other_field.setValue(100)
        self.app.processEvents()

        # партия: 483,75 + 400 = 883,75 ₽; все партии: 2651,25 ₽
        self.assertEqual(page.total_value.text(), money(2651.25))
        self.assertEqual(page.delivery_row.value.text(), money(900.0))
        self.assertEqual(page.other_row.value.text(), money(300.0))
        self.assertEqual(page.markup_row.value.text(), money(795.38))
        self.assertEqual(page.price_block.label.text(), "Цена для клиента за все партии")
        self.assertEqual(page.price_block.value.text(), money(3446.63))
        self.assertIn(money(2651.25), page.price_block.hint.text())
        self.assertNotIn("2\u00a0651,25", page.cost_hint.text())
        # цена партии: 883,75 × 1,3 = 1148,875 ₽; выручка: × 3 = 3446,625 ₽
        self.assertEqual(page.revenue_row.value.text(), money(3446.63))
        self.assertEqual(page.profit_row.value.text(), money(795.38))

    def test_batches_multiply_currency_markup_and_discount(self):
        page = self.window.calc_page
        page.batches_field.setValue(2)
        page.markup_mode.setCurrentIndex(1)
        page.markup_field.setValue(100)
        page.discount_mode.setCurrentIndex(1)
        page.discount_field.setValue(100)
        self.app.processEvents()

        # на партию: 483,75 + 100 − 100 = 483,75 ₽; за две партии — 967,50 ₽
        self.assertEqual(page.markup_row.value.text(), money(200.0))
        self.assertEqual(page.discount_row.value.text(), money(200.0))
        self.assertEqual(page.total_value.text(), money(967.5))
        self.assertEqual(page.price_block.value.text(), money(967.5))
        self.assertEqual(page.revenue_row.value.text(), money(967.5))
        self.assertEqual(page.profit_row.value.text(), money(0.0))
        self.assertEqual(page.unit_price_row.value.text(), money(483.75))
        self.assertIn(money(200.0), page.price_block.hint.text())

    def test_reset_clears_delivery_other_and_discount(self):
        page = self.window.calc_page
        page.batches_field.setValue(3)
        page.delivery_field.setValue(300)
        page.other_field.setValue(100)
        page.discount_field.setValue(10)
        self.app.processEvents()

        page.reset_button.click()
        page.reset_button.click()
        self.app.processEvents()

        self.assertEqual(page.delivery_field.value(), 0.0)
        self.assertEqual(page.other_field.value(), 0.0)
        self.assertEqual(page.discount_field.value(), 0.0)
        self.assertEqual(page.batches(), 1)
        self.assertEqual(page.total_value.text(), money(0.0))

    def test_legacy_discount_state_loads_as_percent(self):
        from costcalc.pages.calc_page import CalcPage

        store = SettingsStore(":memory:")
        store.save_state(
            {
                "calc": {
                    "grams": 120.0,
                    "hours": 2.5,
                    "markup_value": 30.0,
                    "discount": 10.0,
                }
            }
        )
        page = CalcPage(store, self.settings)
        try:
            self.app.processEvents()
            self.assertEqual(page.discount_field.value(), 10.0)
            self.assertEqual(page.discount_mode.currentIndex(), 0)
            self.assertEqual(page.discount_field.suffix(), "%")
            self.assertEqual(page.batches(), 1)
            self.assertEqual(page.price_block.value.text(), money(565.99))
        finally:
            page.deleteLater()
            store.close()

    def test_saved_delivery_and_discount_state_roundtrip(self):
        from costcalc.pages.calc_page import CalcPage

        store = SettingsStore(":memory:")
        source = CalcPage(store, self.settings)
        source.grams_field.setValue(120)
        source.hours_field.setValue(2)
        source.minutes_field.setValue(30)
        source.markup_field.setValue(30)
        source.batches_field.setValue(2)
        source.delivery_field.setValue(300)
        source.other_field.setValue(100)
        source.discount_mode.setCurrentIndex(1)
        source.discount_field.setValue(150)
        self.app.processEvents()

        loaded = CalcPage(store, self.settings)
        try:
            self.app.processEvents()
            self.assertEqual(loaded.delivery_field.value(), 300.0)
            self.assertEqual(loaded.other_field.value(), 100.0)
            self.assertEqual(loaded.batches(), 2)
            self.assertEqual(loaded.discount_mode.currentIndex(), 1)
            self.assertEqual(loaded.discount_field.suffix(), "\u00a0₽")
            self.assertEqual(loaded.discount_field.value(), 150.0)
            self.assertEqual(loaded.total_value.text(), money(1767.5))
            self.assertEqual(loaded.markup_row.value.text(), money(530.25))
            self.assertEqual(loaded.discount_row.value.text(), money(300.0))
            self.assertEqual(loaded.price_block.value.text(), money(1997.75))
            self.assertEqual(loaded.revenue_row.label.text(), "Выручка")
            self.assertEqual(loaded.revenue_row.value.text(), money(1997.75))
            self.assertEqual(loaded.profit_row.value.text(), money(230.25))
        finally:
            loaded.deleteLater()
            source.deleteLater()
            store.close()

    def test_navigation(self):
        self.window.select_page("settings")
        self.assertTrue(self.window.nav_buttons["settings"].isChecked())
        self.window.select_page("calc")
        self.assertEqual(self.window.stack.currentIndex(), 0)

    def test_calculator_tab_is_registered(self):
        window = self.window
        self.assertEqual(len(window.nav_buttons), 3)
        self.assertIn("calculator", window.nav_buttons)
        self.assertIsInstance(window.calculator_page, QWidget)
        window.select_page("calculator")
        self.assertEqual(window.stack.currentIndex(), 2)

    def test_calculator_page_computes_expression(self):
        window = self.window
        page = window.calculator_page
        window.select_page("calculator")
        self.app.processEvents()
        for text in ("2", "+", "3", "×", "4"):
            page._buttons[text].click()
        page._buttons["="].click()
        self.assertEqual(page.display.text(), "14")

        page._buttons["C"].click()
        self.assertEqual(page.display.text(), "0")

        for text in ("2", "×", "(", "3", "+", "4", ")", "−", "5", "="):
            page._buttons[text].click()
        self.assertEqual(page.display.text(), "9")

        page._buttons["C"].click()
        self.assertEqual(page.display.text(), "0")

    def test_calculator_keyboard_input(self):
        window = self.window
        page = window.calculator_page
        window.select_page("calculator")
        self.app.processEvents()
        page.display.setFocus()
        QTest.keyClicks(page.display, "2+3*4")
        page._buttons["="].click()
        self.assertEqual(page.display.text(), "14")

    def test_calculator_backspace(self):
        window = self.window
        page = window.calculator_page
        window.select_page("calculator")
        self.app.processEvents()
        page.display.setFocus()
        QTest.keyClicks(page.display, "1234")
        page._buttons["←"].click()
        self.assertEqual(page.display.text(), "123")

    def test_calculator_edit_in_line(self):
        window = self.window
        page = window.calculator_page
        window.select_page("calculator")
        self.app.processEvents()
        page.display.setText("2+3")
        page.display.setCursorPosition(2)
        page.display.insert("4")
        self.assertEqual(page.display.text(), "2+43")

    def test_calculator_shows_live_preview_and_history(self):
        window = self.window
        page = window.calculator_page
        window.select_page("calculator")
        self.app.processEvents()
        page._clear_history()

        for text in ("2", "+", "3", "×", "4"):
            page._buttons[text].click()
        self.assertEqual(page.preview_label.text(), "= 14")

        page._buttons["="].click()
        self.assertEqual(page.display.text(), "14")
        self.assertEqual(page.preview_label.text(), "")
        self.assertEqual(page.history_list.count(), 1)
        self.assertIn("2+3×4", page.history_list.item(0).text())
        page._clear_history()

    def test_calculator_percent_and_new_expression(self):
        window = self.window
        page = window.calculator_page
        window.select_page("calculator")
        self.app.processEvents()
        page._clear_history()

        for text in ("2", "0", "0", "+", "1", "0", "%"):
            page._buttons[text].click()
        page._buttons["="].click()
        self.assertEqual(page.display.text(), "220")

        # После результата цифра начинает новое выражение, а не дописывается.
        page._buttons["7"].click()
        self.assertEqual(page.display.text(), "7")

    def test_calculator_clear_history_requires_confirmation(self):
        window = self.window
        page = window.calculator_page
        window.select_page("calculator")
        self.app.processEvents()
        page._clear_history()

        for text in ("2", "+", "2"):
            page._buttons[text].click()
        page._buttons["="].click()
        self.assertEqual(len(page._history_entries), 1)

        button = page.clear_history_button
        button.click()
        self.assertEqual(len(page._history_entries), 1)
        self.assertTrue(button.isArmed())
        self.assertEqual(button.text(), "Точно?")

        button.click()
        self.assertEqual(page._history_entries, [])
        self.assertFalse(button.isArmed())
        self.assertEqual(button.text(), "Очистить")
        self.assertFalse(button.isEnabled())

    def test_calculator_clear_history_can_be_cancelled(self):
        window = self.window
        page = window.calculator_page
        window.select_page("calculator")
        self.app.processEvents()
        page._clear_history()

        for text in ("3", "+", "4"):
            page._buttons[text].click()
        page._buttons["="].click()
        button = page.clear_history_button

        button.click()
        self.assertTrue(button.isArmed())
        button.reset()
        self.assertFalse(button.isArmed())
        self.assertEqual(button.text(), "Очистить")
        self.assertEqual(len(page._history_entries), 1)

    def test_calc_reset_requires_confirmation(self):
        page = self.window.calc_page
        page.grams_field.setValue(120)
        self.app.processEvents()

        button = page.reset_button
        button.click()
        self.assertEqual(page.grams(), 120)
        self.assertTrue(button.isArmed())
        self.assertEqual(button.text(), "Точно?")

        button.click()
        self.assertEqual(page.grams(), 0)
        self.assertFalse(button.isArmed())
        self.assertEqual(button.text(), "Очистить")

    def test_grams_hint_estimates_print_time(self):
        window = self.window
        page = window.calc_page
        settings_page = window.settings_page

        settings_page.speed_field.setValue(20)
        page.grams_field.setValue(50)
        self.app.processEvents()
        self.assertIn("2,5", page.grams_hint.text())
        self.assertIn("20", page.grams_hint.text())
        self.assertIn("г/ч", page.grams_hint.text())

        settings_page.speed_field.setValue(10)
        self.app.processEvents()
        self.assertIn("5", page.grams_hint.text())

        settings_page.speed_field.setValue(0)
        self.app.processEvents()
        self.assertIn("настройках", page.grams_hint.text())

        page.grams_field.setValue(0)
        settings_page.speed_field.setValue(20)
        self.app.processEvents()
        self.assertEqual(page.grams_hint.text(), "")

    def test_calculator_backspace_respects_cursor(self):
        page = self.window.calculator_page
        page._set_text("1234", cursor=2)
        page._buttons["←"].click()
        self.assertEqual(page.display.text(), "134")

    def test_layout_switches_to_two_columns_on_wide_window(self):
        window = self.window
        self.window.select_page("calc")
        try:
            window.resize(900, 760)
            self.app.processEvents()
            self.assertEqual(window.calc_page.grid.columns(), 1)
            self.assertLess(window._sidebar.width(), 120)

            window.resize(1500, 860)
            self.app.processEvents()
            self.assertEqual(window.calc_page.grid.columns(), 2)
            self.assertGreater(window._sidebar.width(), 120)

            window.select_page("settings")
            self.app.processEvents()
            self.assertEqual(window.settings_page.grid.columns(), 2)

            window.resize(1000, 700)
            self.app.processEvents()
            self.assertEqual(window.settings_page.grid.columns(), 1)
            window.select_page("calc")
        finally:
            window.resize(1180, 800)
            self.app.processEvents()

    def test_default_window_shows_price_before_cost(self):
        window = self.window
        try:
            window.resize(1180, 800)
            self.app.processEvents()
            grid = window.calc_page.grid
            self.assertEqual(grid.columns(), 1)

            usage, price, cost = grid.cards()
            usage_pos = usage.mapTo(grid, QPoint(0, 0))
            price_pos = price.mapTo(grid, QPoint(0, 0))
            cost_pos = cost.mapTo(grid, QPoint(0, 0))
            self.assertLess(usage_pos.y(), price_pos.y(), "цена должна идти после расхода")
            self.assertLess(price_pos.y(), cost_pos.y(), "цена должна быть выше себестоимости")
        finally:
            window.resize(1180, 800)
            self.app.processEvents()

    def test_wide_layout_places_price_in_right_column(self):
        window = self.window
        try:
            window.resize(1280, 840)
            self.app.processEvents()
            grid = window.calc_page.grid
            self.assertEqual(grid.columns(), 2)

            usage, price, cost = grid.cards()
            usage_pos = usage.mapTo(grid, QPoint(0, 0))
            price_pos = price.mapTo(grid, QPoint(0, 0))
            cost_pos = cost.mapTo(grid, QPoint(0, 0))
            self.assertEqual(usage_pos.x(), cost_pos.x(), "расход и себестоимость — левая колонка")
            self.assertGreater(price_pos.x(), usage_pos.x(), "цена — правая колонка")
            self.assertLessEqual(
                abs(price_pos.y() - usage_pos.y()), 1, "колонки начинаются сверху"
            )
        finally:
            window.resize(1180, 800)
            self.app.processEvents()

    def test_amount_field_suffix_stays_inside_frame(self):
        window = self.window
        try:
            window.select_page("settings")
            self.app.processEvents()
            field = window.settings_page.spool_price_field
            suffix = field.suffix_label
            self.assertLessEqual(
                suffix.geometry().right(), field.width() - 1, "суффикс обрезан рамкой"
            )
            self.assertGreaterEqual(
                suffix.geometry().left(), field.edit.geometry().right(), "суффикс налезает на ввод"
            )
        finally:
            window.select_page("calc")
            self.app.processEvents()

    def test_page_content_is_top_aligned(self):
        window = self.window
        try:
            window.resize(1500, 900)
            self.app.processEvents()
            for page_id, page in (
                ("calc", window.calc_page),
                ("settings", window.settings_page),
            ):
                window.select_page(page_id)
                self.app.processEvents()
                title = page.findChild(QLabel, "pageTitle")
                self.assertIsNotNone(title)
                top = title.mapTo(page, QPoint(0, 0)).y()
                self.assertLessEqual(top, 40, "контент прижат к низу окна")
        finally:
            window.select_page("calc")
            window.resize(1180, 800)
            self.app.processEvents()

    def test_empty_price_is_muted_dash(self):
        page = self.window.calc_page
        try:
            page.grams_field.clear()
            page.hours_field.clear()
            page.minutes_field.clear()
            page.markup_field.clear()
            self.app.processEvents()

            self.assertEqual(page.price_block.value.text(), "—")
            self.assertTrue(page.price_block.property("empty"))
            self.assertEqual(page.markup_row.value.text(), "—")
            self.assertEqual(page.per_gram_row.value.text(), "—")
        finally:
            page.grams_field.setValue(120)
            page.hours_field.setValue(2)
            page.minutes_field.setValue(30)
            page.markup_field.setValue(30)
            self.app.processEvents()

    def test_db_path_is_selectable_and_wraps(self):
        label = self.window.settings_page.db_path_label
        self.assertTrue(label.wordWrap())
        self.assertTrue(label.textInteractionFlags() & Qt.TextSelectableByMouse)
        self.assertEqual(label.text(), str(self.store.path))
        self.assertEqual(label.toolTip(), str(self.store.path))

    def test_content_column_never_exceeds_max_width(self):
        window = self.window
        self.window.select_page("calc")
        try:
            window.resize(2400, 1000)
            self.app.processEvents()
            self.assertLessEqual(window.calc_page._column.width(), MAX_CONTENT_WIDTH)
            self.assertEqual(window.calc_page.grid.columns(), 2)
        finally:
            window.resize(1180, 800)
            self.app.processEvents()

    def test_ui_scale_changes_and_persists(self):
        window = self.window
        page = window.settings_page
        try:
            base_sheet = self.app.styleSheet()
            base_switch = window.theme_switch.sizeHint().width()

            page.scale_control.setCurrentIndex(3)  # 125 %
            self.app.processEvents()

            self.assertAlmostEqual(window._settings.ui_scale, 1.25)
            self.assertNotEqual(self.app.styleSheet(), base_sheet)
            self.assertGreater(window.theme_switch.sizeHint().width(), base_switch)
            self.assertAlmostEqual(self.store.load_settings().ui_scale, 1.25)

            page.scale_control.setCurrentIndex(0)  # 90 %
            self.app.processEvents()
            self.assertLess(window.theme_switch.sizeHint().width(), base_switch)
        finally:
            page.scale_control.setCurrentIndex(1)
            self.app.processEvents()

    def test_fit_to_screen_uses_available_geometry(self):
        window = self.window
        try:
            window.fit_to_screen(_FakeScreen(1024, 700))
            self.app.processEvents()
            self.assertLessEqual(window.width(), 1024)
            self.assertLessEqual(window.height(), 700)
            self.assertLessEqual(window.minimumWidth(), 1024)
        finally:
            window.resize(1180, 800)
            window.setMinimumSize(MIN_WINDOW_WIDTH, 560)
            self.app.processEvents()

    def test_window_stays_centered_on_screen(self):
        window = self.window
        screen = _FakeScreen(1920, 1080)
        try:
            window._active_screen = lambda: screen
            window.fit_to_screen(screen)
            self.app.processEvents()
            self._assert_centered(screen)

            window.resize(1000, 700)
            self.app.processEvents()
            self._assert_centered(screen)

            window.resize(1600, 900)
            self.app.processEvents()
            self._assert_centered(screen)
        finally:
            window._active_screen = self._real_screen
            window.resize(1180, 800)
            self.app.processEvents()

    def test_window_is_clamped_when_bigger_than_screen(self):
        window = self.window
        screen = _FakeScreen(900, 650)
        try:
            window._active_screen = lambda: screen
            window.setMinimumSize(400, 300)
            window.resize(1300, 900)
            self.app.processEvents()
            frame = window.frameGeometry()
            self.assertGreaterEqual(frame.x(), screen.availableGeometry().left())
            self.assertGreaterEqual(frame.y(), screen.availableGeometry().top())
        finally:
            window._active_screen = self._real_screen
            window.setMinimumSize(MIN_WINDOW_WIDTH, 560)
            window.resize(1180, 800)
            self.app.processEvents()

    def test_theme_toggle_fits_in_compact_sidebar(self):
        window = self.window
        page = window.settings_page
        try:
            for index in (0, 1, 3):  # 90 %, 100 %, 125 %
                page.scale_control.setCurrentIndex(index)
                self.app.processEvents()
                window.resize(MIN_WINDOW_WIDTH, 640)
                self.app.processEvents()

                switch = window.theme_switch
                self.assertFalse(window._compact_sidebar is False)
                self.assertGreaterEqual(
                    switch.width(), switch.sizeHint().width(), "тумблер сжат"
                )
                self.assertLessEqual(window._sidebar.width(), 120, "сайдбар не компактный")

                box = switch.parentWidget()
                position = switch.mapTo(box, switch.rect().topLeft())
                self.assertGreaterEqual(position.x(), 0, "тумблер обрезан слева")
                self.assertLessEqual(
                    position.x() + switch.width(), box.width(), "тумблер обрезан справа"
                )
        finally:
            page.scale_control.setCurrentIndex(1)
            window.resize(1180, 800)
            self.app.processEvents()

    def _real_screen(self):
        return self.window.screen() or self.app.primaryScreen()

    def _wait_theme_animation(self) -> None:
        """Даёт анимации темы и тумблера полностью завершиться."""
        QTest.qWait(THEME_ANIMATION_MS + 100)
        self.app.processEvents()

    def _assert_centered(self, screen) -> None:
        available = screen.availableGeometry()
        frame = self.window.frameGeometry()
        delta_x = abs((frame.x() + frame.width() // 2) - (available.x() + available.width() // 2))
        delta_y = abs((frame.y() + frame.height() // 2) - (available.y() + available.height() // 2))
        self.assertLessEqual(delta_x, 2, "окно смещено по горизонтали")
        self.assertLessEqual(delta_y, 2, "окно смещено по вертикали")

    def test_settings_page_updates_calculation(self):
        page = self.window.settings_page
        page.amortization_field.setValue(200)
        self.app.processEvents()
        # 180 пластик + 500 амортизация (200 ₽/ч × 2,5 ч) + 3,75 электричество
        self.assertAlmostEqual(_parse_money(self.window.calc_page.total_value.text()), 683.75)
        page.amortization_field.setValue(120)
        self.app.processEvents()
        self.assertAlmostEqual(_parse_money(self.window.calc_page.total_value.text()), 483.75)

    def test_theme_switch_changes_stylesheet(self):
        before = self.app.styleSheet()
        self.window.theme_switch.setChecked(False)
        self.app.processEvents()
        self.assertNotEqual(self.app.styleSheet(), before)
        self.assertEqual(self.window._settings.theme, "light")
        self.window.theme_switch.setChecked(True)
        self.app.processEvents()
        self.assertEqual(self.window._settings.theme, "dark")

    def test_theme_switch_syncs_settings_page(self):
        window = self.window
        page = window.settings_page
        try:
            window.theme_switch.setChecked(False)
            self.app.processEvents()
            self.assertEqual(page._settings.theme, THEME_LIGHT)
            self.assertFalse(page.theme_row.switch.isChecked())

            page.amortization_field.setValue(200)
            page._save_now()
            self.assertEqual(self.store.load_settings().theme, THEME_LIGHT)
        finally:
            page.amortization_field.setValue(120)
            window.theme_switch.setChecked(True)
            self._wait_theme_animation()
            self.assertEqual(window._settings.theme, THEME_DARK)

    def test_theme_switch_is_animated(self):
        window = self.window
        switch = window.theme_switch
        switch.setChecked(True, animate=False)
        self.app.processEvents()
        try:
            switch.setChecked(False)
            self.app.processEvents()
            self.assertEqual(switch._animation.state(), QAbstractAnimation.Running)
            self.assertIsNotNone(window._theme_overlay)

            self._wait_theme_animation()
            self.assertEqual(switch._progress, 0.0)
            self.assertIsNone(window._theme_overlay)
        finally:
            switch.setChecked(True)
            self._wait_theme_animation()

    def test_amount_field_marks_focus(self):
        field = self.window.calc_page.grams_field
        field.edit.setFocus()
        self.app.processEvents()
        self.assertTrue(field.property("focused"))

        field.edit.clearFocus()
        self.app.processEvents()
        self.assertFalse(field.property("focused"))

    def test_app_icon_is_rendered(self):
        from costcalc.icons import APP_ICON_FILE, app_icon, load_app_icon, nav_icon

        icon = app_icon()
        pixmap = icon.pixmap(256, 256)
        self.assertEqual(pixmap.size().width(), 256)
        self.assertFalse(pixmap.isNull())

        # файл иконки лежит в репозитории и читается
        self.assertTrue(APP_ICON_FILE.exists(), "нет costcalc/assets/icon.png")
        file_icon = load_app_icon()
        self.assertFalse(file_icon.isNull())
        self.assertTrue(file_icon.availableSizes())

        # ICO с многослойными размерами для Windows
        ico = APP_ICON_FILE.with_suffix(".ico")
        self.assertTrue(ico.exists(), "нет costcalc/assets/icon.ico")
        self.assertEqual(ico.read_bytes()[:4], b"\x00\x00\x01\x00")

        for name in ("calc", "settings"):
            nav = nav_icon(name, "#ffffff")
            self.assertFalse(nav.pixmap(20, 20).isNull())

    def test_export_button_state_follows_input(self):
        page = self.window.calc_page
        page.grams_field.clear()
        self.app.processEvents()
        self.assertFalse(page.export_button.isEnabled())

        page.grams_field.setValue(120)
        self.app.processEvents()
        self.assertTrue(page.export_button.isEnabled())

    def test_export_saves_csv_and_remembers_directory(self):
        page = self.window.calc_page
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "отчёт.csv"
            result = page.save_report(target)

            self.assertEqual(result, target)
            self.assertTrue(target.exists())
            self.assertEqual(target.read_bytes()[:3], b"\xef\xbb\xbf")
            text = target.read_text(encoding="utf-8-sig")

            state = self.store.load_state()["calc"]
            self.assertEqual(Path(state["export_dir"]), Path(tmp))

        self.assertIn("Итого себестоимость", text)
        self.assertIn("483,75", text)
        self.assertIn("Выручка", text)
        self.assertIn("Заработок", text)
        self.assertIn("Сохранено", page.export_status.text())
        self.assertEqual(page.export_status.toolTip(), str(target))

    def test_export_saves_pdf(self):
        page = self.window.calc_page
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "отчёт.pdf"
            self.assertEqual(page.save_report(target), target)
            data = target.read_bytes()

        self.assertTrue(data.startswith(b"%PDF"))
        self.assertGreater(len(data), 1000)
        self.assertIn("Сохранено", page.export_status.text())

    def test_export_refuses_empty_report(self):
        page = self.window.calc_page
        page.grams_field.clear()
        self.app.processEvents()

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "отчёт.pdf"
            self.assertIsNone(page.save_report(target))
            self.assertFalse(target.exists())

        self.assertIn("расход пластика", page.export_status.text())

    def test_export_appends_suffix_by_filter(self):
        page = self.window.calc_page
        self.assertEqual(
            page._with_suffix(Path("отчёт"), "Таблица CSV (*.csv)"),
            Path("отчёт.csv"),
        )
        self.assertEqual(
            page._with_suffix(Path("отчёт"), "PDF-отчёт (*.pdf)"),
            Path("отчёт.pdf"),
        )
        # явное расширение пользователя важнее выбранного фильтра
        self.assertEqual(
            page._with_suffix(Path("отчёт.CSV"), "PDF-отчёт (*.pdf)"),
            Path("отчёт.CSV"),
        )
        # точки в имени файла не считаются расширением
        self.assertEqual(
            page._with_suffix(Path("отчёт 06.12"), "Таблица CSV (*.csv)"),
            Path("отчёт 06.12.csv"),
        )

    def test_export_button_saves_with_selected_filter(self):
        page = self.window.calc_page
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "отчёт"
            with patch(
                "costcalc.pages.calc_page.QFileDialog.getSaveFileName",
                return_value=(str(target), "Таблица CSV (*.csv)"),
            ):
                page.export_button.click()
                self.app.processEvents()

            saved = target.with_suffix(".csv")
            self.assertTrue(saved.exists(), "расширение не дописано по фильтру")

    def test_export_reports_unwritable_path(self):
        page = self.window.calc_page
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "нет-папки" / "отчёт.pdf"
            self.assertIsNone(page.save_report(target))

        self.assertIn("Не удалось сохранить", page.export_status.text())

    def test_screenshots(self):
        SHOT_DIR.mkdir(parents=True, exist_ok=True)
        for theme, name in (("dark", "calc_dark"), ("light", "calc_light")):
            self.window.theme_switch.setChecked(theme == "dark")
            self._wait_theme_animation()
            self.window.grab().save(str(SHOT_DIR / f"{name}.png"))
        self.window.select_page("settings")
        self.app.processEvents()
        self.window.grab().save(str(SHOT_DIR / "settings_light.png"))
        self.window.theme_switch.setChecked(True)
        self._wait_theme_animation()
        self.window.grab().save(str(SHOT_DIR / "settings_dark.png"))

        self.window.select_page("calculator")
        page = self.window.calculator_page
        page._clear_history()
        for text in ("2", "+", "3", "×", "4"):
            page._buttons[text].click()
        self.app.processEvents()
        self.window.grab().save(str(SHOT_DIR / "calculator_dark.png"))
        page._clear_history()
        self.window.select_page("calc")


if __name__ == "__main__":
    unittest.main(verbosity=2)