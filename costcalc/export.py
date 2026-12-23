"""Экспорт текущего расчёта детали в PDF и CSV.

Модуль не импортирует Qt на уровне файла: CSV и построение строк отчёта
тестируются без графики. Qt подтягивается только при записи PDF.
"""

from __future__ import annotations

import csv
import html
import io
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import __version__
from .calculator import (
    CostBreakdown,
    DiscountResult,
    MarkupResult,
    apply_discount,
    apply_markup,
    calculate,
    estimate_hourly_price,
    margin_percent,
    profit_amount,
)
from .format import NBSP, grams_text, hours_text, money, number, percent
from .models import MARKUP_CURRENCY, MARKUP_PERCENT, Settings

APP_NAME = "Cost of Print"
REPORT_TITLE = "Расчёт детали"
CSV_DELIMITER = ";"
CSV_HEADER = ("Раздел", "Показатель", "Значение", "Единица")

SECTION_INPUT = "Исходные данные"
SECTION_SETTINGS = "Параметры из настроек"
SECTION_COST = "Себестоимость"
SECTION_PRICE = "Цена для клиента"

TOTAL_LABELS = (
    "Итого себестоимость",
    "Итоговая цена",
    "Выручка",
    "Заработок",
)


def _decimal(value: float, decimals: int = 2) -> str:
    """Число для CSV: без разрядов, с десятичной запятой."""
    return number(value, decimals).replace(NBSP, "")


def _trim(value: float, decimals: int = 2) -> str:
    """Компактное число без лишних нулей: «120», «2,5»."""
    text = _decimal(value, decimals).rstrip("0").rstrip(",")
    return text or "0"


@dataclass(frozen=True)
class ReportRow:
    """Строка отчёта: отдельное представление для PDF и для CSV."""

    label: str
    display: str
    csv_value: str = ""
    unit: str = ""


@dataclass(frozen=True)
class ReportSection:
    """Раздел отчёта с набором строк."""

    title: str
    rows: tuple[ReportRow, ...]


@dataclass(frozen=True)
class CalcReport:
    """Снимок ввода и настроек, из которого строится отчёт.

    Формулы не дублируются: свойства обращаются к тем же функциям из
    ``calculator``, что и интерфейс, поэтому файл совпадает с экраном.
    """

    grams: float
    hours: float
    quantity: int = 1
    batches: int = 1
    markup_value: float = 0.0
    markup_mode: str = MARKUP_PERCENT
    discount_value: float = 0.0
    discount_mode: str = MARKUP_PERCENT
    delivery_cost: float = 0.0
    other_costs: float = 0.0
    settings: Settings = field(default_factory=Settings)
    created: datetime = field(default_factory=datetime.now)

    def __post_init__(self) -> None:
        object.__setattr__(self, "grams", max(0.0, float(self.grams)))
        object.__setattr__(self, "hours", max(0.0, float(self.hours)))
        object.__setattr__(self, "quantity", max(1, int(round(float(self.quantity)))))
        object.__setattr__(self, "batches", max(1, int(round(float(self.batches)))))
        object.__setattr__(self, "markup_value", max(0.0, float(self.markup_value)))
        object.__setattr__(self, "discount_value", max(0.0, float(self.discount_value)))
        object.__setattr__(self, "delivery_cost", max(0.0, float(self.delivery_cost)))
        object.__setattr__(self, "other_costs", max(0.0, float(self.other_costs)))
        if self.markup_mode not in (MARKUP_PERCENT, MARKUP_CURRENCY):
            raise ValueError(f"Неизвестный режим наценки: {self.markup_mode!r}")
        if self.discount_mode not in (MARKUP_PERCENT, MARKUP_CURRENCY):
            raise ValueError(f"Неизвестный режим скидки: {self.discount_mode!r}")

    @property
    def breakdown(self) -> CostBreakdown:
        return calculate(
            self.grams,
            self.hours,
            self.settings,
            quantity=self.quantity,
            delivery_cost=self.delivery_cost,
            other_costs=self.other_costs,
            batches=self.batches,
        )

    @property
    def markup(self) -> MarkupResult:
        breakdown = self.breakdown
        return apply_markup(
            breakdown.total_cost,
            self.markup_value,
            self.markup_mode,
            grams=breakdown.plastic_grams,
        )

    @property
    def discount(self) -> DiscountResult:
        return apply_discount(
            self.markup.final_price,
            self.discount_value,
            self.discount_mode,
        )

    @property
    def unit_price(self) -> float:
        return self.discount.final_price / self.quantity

    @property
    def total_markup(self) -> float:
        """Наценка в рублях за все партии."""
        return self.markup.markup_amount * self.batches

    @property
    def total_discount(self) -> float:
        """Скидка в рублях за все партии."""
        return self.discount.discount_amount * self.batches

    @property
    def total_revenue(self) -> float:
        """Выручка за все партии."""
        return self.discount.final_price * self.batches

    @property
    def total_cost(self) -> float:
        """Себестоимость всех партий."""
        return self.breakdown.total_batches_cost

    @property
    def profit(self) -> float:
        """Заработок за все партии: выручка минус себестоимость."""
        return profit_amount(self.total_cost, self.total_revenue)

    @property
    def margin(self) -> float:
        return margin_percent(self.breakdown.total_cost, self.discount.final_price)

    @property
    def has_data(self) -> bool:
        """Есть ли что сохранять: без расхода пластика расчёт пустой."""
        return self.grams > 0


def report_sections(report: CalcReport) -> tuple[ReportSection, ...]:
    """Собирает полный отчёт: ввод, настройки, себестоимость и цену."""
    breakdown = report.breakdown
    markup = report.markup
    discount = report.discount
    settings = report.settings

    def row(label: str, display: str, csv_value: str = "", unit: str = "") -> ReportRow:
        return ReportRow(label, display, csv_value, unit)

    def text_row(label: str, text: str) -> ReportRow:
        """Строка без числа: значение одинаковое в PDF и CSV."""
        return row(label, text, text)

    def money_row(
        label: str,
        value: float,
        decimals: int = 2,
        unit: str = "₽",
    ) -> ReportRow:
        display = money(value, decimals)
        if unit != "₽":
            display = f"{display}/{unit.removeprefix('₽/')}"
        return row(label, display, _decimal(value, decimals), unit)

    def percent_row(label: str, value: float, decimals: int = 1) -> ReportRow:
        return row(label, percent(value, decimals), _decimal(value, decimals), "%")

    def grams_row(label: str, value: float) -> ReportRow:
        return row(label, grams_text(value), _trim(value), "г")

    def hours_row(label: str, value: float) -> ReportRow:
        return row(label, hours_text(value), _trim(value), "ч")

    def per_unit_row(label: str, value: float, unit: str) -> ReportRow:
        return row(label, f"{money(value)}/{unit}", _decimal(value), f"₽/{unit}")

    input_rows = [
        text_row("Дата", report.created.strftime("%d.%m.%Y %H:%M")),
        grams_row("Пластик на деталь", report.grams),
        hours_row("Время печати на деталь", report.hours),
        row(
            "Количество деталей в партии",
            f"{report.quantity}{NBSP}шт",
            str(report.quantity),
            "шт",
        ),
        row(
            "Количество партий",
            f"{report.batches}{NBSP}шт",
            str(report.batches),
            "шт",
        ),
    ]
    if report.quantity > 1:
        input_rows.append(grams_row("Пластик на партию", breakdown.plastic_grams))
        input_rows.append(hours_row("Время печати на партию", breakdown.hours))
    if report.batches > 1:
        input_rows.append(
            row(
                "Всего деталей",
                f"{breakdown.total_quantity}{NBSP}шт",
                str(breakdown.total_quantity),
                "шт",
            )
        )
        input_rows.append(
            grams_row("Пластик на все партии", breakdown.total_plastic_grams)
        )
        input_rows.append(
            hours_row("Время печати на все партии", breakdown.total_hours)
        )

    price_per_gram = settings.plastic_price_per_gram()
    cost_per_hour = settings.electricity_cost_per_hour()
    settings_rows = [
        money_row("Цена катушки", settings.plastic_spool_price),
        grams_row("Вес катушки", settings.plastic_spool_weight),
        per_unit_row("Цена грамма", price_per_gram, "г"),
        money_row("Амортизация принтера", settings.printer_amortization_hour, unit="₽/ч"),
        row(
            "Потребление принтера",
            f"{_trim(settings.printer_power_watts)}{NBSP}Вт",
            _trim(settings.printer_power_watts),
            "Вт",
        ),
        money_row("Тариф", settings.electricity_tariff_kwh, unit="₽/кВт·ч"),
        money_row("Электричество в час", cost_per_hour, unit="₽/ч"),
    ]
    if settings.print_speed_grams_per_hour > 0:
        settings_rows.append(
            row(
                "Средний расход пластика",
                f"{_trim(settings.print_speed_grams_per_hour)}{NBSP}г/ч",
                _trim(settings.print_speed_grams_per_hour),
                "г/ч",
            )
        )
    settings_rows.append(
        per_unit_row(
            "Стоимость часа печати",
            estimate_hourly_price(settings),
            "ч",
        )
    )

    cost_total_label = (
        "Итого себестоимость за все партии"
        if report.batches > 1
        else "Итого себестоимость"
    )
    cost_rows = [
        money_row("Пластик", breakdown.total_plastic_cost),
        money_row("Амортизация принтера", breakdown.total_amortization_cost),
        money_row("Электричество", breakdown.total_electricity_cost),
        money_row("Доставка", breakdown.total_delivery_cost),
        money_row("Прочие расходы", breakdown.total_other_costs),
        money_row(cost_total_label, breakdown.total_batches_cost),
    ]
    if breakdown.total_quantity > 1:
        cost_rows.append(money_row("Себестоимость детали", breakdown.unit_cost))
    cost_rows.append(per_unit_row("Себестоимость грамма", breakdown.cost_per_gram, "г"))
    cost_rows.append(per_unit_row("Себестоимость часа печати", breakdown.cost_per_hour, "ч"))

    if report.markup_mode == MARKUP_PERCENT:
        markup_row = percent_row("Наценка", report.markup_value)
    else:
        markup_row = money_row("Наценка", report.markup_value)
    if report.discount_mode == MARKUP_PERCENT:
        discount_row = percent_row("Скидка", report.discount_value)
    else:
        discount_row = money_row("Скидка", report.discount_value)

    total_label = (
        "Итоговая цена за все партии"
        if report.batches > 1
        else (
            "Итоговая цена"
            if report.quantity <= 1
            else f"Итоговая цена за {report.quantity}{NBSP}шт"
        )
    )
    price_per_gram_value = (
        report.total_revenue / breakdown.total_plastic_grams
        if breakdown.total_plastic_grams > 0
        else 0.0
    )
    price_rows = [
        text_row(
            "Режим наценки",
            "в процентах" if report.markup_mode == MARKUP_PERCENT else "в рублях",
        ),
        markup_row,
        money_row("Наценка в рублях", report.total_markup),
        percent_row("Наценка, %", markup.markup_percent),
        text_row(
            "Режим скидки",
            "в процентах" if report.discount_mode == MARKUP_PERCENT else "в рублях",
        ),
        discount_row,
        percent_row("Скидка, %", discount.discount_percent),
        money_row("Сумма скидки", report.total_discount),
        money_row(total_label, report.total_revenue),
        money_row("Выручка", report.total_revenue),
        money_row("Заработок", report.profit),
        money_row("Цена за деталь", report.unit_price),
        per_unit_row("Цена за грамм", price_per_gram_value, "г"),
        percent_row("Рентабельность", report.margin),
    ]

    return (
        ReportSection(SECTION_INPUT, tuple(input_rows)),
        ReportSection(SECTION_SETTINGS, tuple(settings_rows)),
        ReportSection(SECTION_COST, tuple(cost_rows)),
        ReportSection(SECTION_PRICE, tuple(price_rows)),
    )


def report_csv(report: CalcReport) -> str:
    """Отчёт в виде CSV с разделителем «;» и десятичной запятой."""
    buffer = io.StringIO(newline="")
    writer = csv.writer(
        buffer,
        delimiter=CSV_DELIMITER,
        lineterminator="\r\n",
    )
    writer.writerow(CSV_HEADER)
    for section in report_sections(report):
        for item in section.rows:
            writer.writerow((section.title, item.label, item.csv_value, item.unit))
    return buffer.getvalue()


def report_html(report: CalcReport) -> str:
    """HTML для PDF: заголовок, разделы и выделенный итог."""
    parts = [
        "<!DOCTYPE html><html><head><meta charset=\"utf-8\"></head><body>",
        '<table width="100%" cellspacing="0" cellpadding="0"><tr>'
        f'<td><font color="#6b7280" size="2">{APP_NAME}</font></td>'
        f'<td align="right"><font color="#6b7280" size="2">'
        f'{html.escape(report.created.strftime("%d.%m.%Y %H:%M"))}'
        "</font></td></tr></table>",
        f"<h1>{REPORT_TITLE}</h1>",
    ]

    for section in report_sections(report):
        highlight_section = section.title in (SECTION_COST, SECTION_PRICE)
        parts.append(f"<h2>{html.escape(section.title)}</h2>")
        parts.append('<table width="100%" cellspacing="0" cellpadding="5">')
        for item in section.rows:
            highlight = highlight_section and (
                item.label in TOTAL_LABELS
                or item.label.startswith("Итоговая цена")
                or item.label.startswith("Итого себестоимость")
            )
            background = ' bgcolor="#eef4ff"' if highlight else ""
            label = html.escape(item.label)
            value = html.escape(item.display)
            if highlight:
                label = f"<b>{label}</b>"
                value = f"<b>{value}</b>"
            parts.append(
                f'<tr><td width="64%"{background}>{label}</td>'
                f'<td align="right"{background}>{value}</td></tr>'
            )
        parts.append("</table>")

    parts.append(
        f'<p><font color="#6b7280" size="1">'
        f"Сформировано в {APP_NAME} v{__version__}</font></p>"
    )
    parts.append("</body></html>")
    return "\n".join(parts)


def write_csv(path: str | Path, report: CalcReport) -> None:
    """Сохраняет CSV в UTF-8 с BOM, чтобы Excel открыл кириллицу."""
    Path(path).write_text(report_csv(report), encoding="utf-8-sig", newline="")


def write_pdf(path: str | Path, report: CalcReport) -> None:
    """Сохраняет PDF-отчёт через Qt; импорт Qt ленивый — только здесь."""
    from PySide6.QtCore import QMarginsF
    from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter, QTextDocument
    from PySide6.QtWidgets import QApplication

    writer = QPdfWriter(str(path))
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Unit.Millimeter)
    writer.setResolution(300)
    writer.setTitle(f"{REPORT_TITLE} — {APP_NAME}")

    document = QTextDocument()
    app = QApplication.instance()
    if app is not None:
        document.setDefaultFont(app.font())
    document.setHtml(report_html(report))
    document.print_(writer)
    # QPdfWriter не бросает исключение, если каталог недоступен, — проверяем файл.
    del writer

    target = Path(path)
    if not target.is_file() or target.stat().st_size == 0:
        raise OSError("не удалось записать PDF-файл")


def write_report(path: str | Path, report: CalcReport) -> None:
    """Пишет отчёт в формате, который задаёт расширение файла."""
    target = Path(path)
    suffix = target.suffix.lower()
    if suffix == ".pdf":
        write_pdf(target, report)
    elif suffix == ".csv":
        write_csv(target, report)
    else:
        raise ValueError(
            f"Поддерживаются только файлы .pdf и .csv, а не {target.name!r}"
        )


def suggested_filename(report: CalcReport, suffix: str = ".pdf") -> str:
    """Имя файла по умолчанию: «Расчёт детали 2026-12-06.pdf»."""
    if not suffix.startswith("."):
        suffix = "." + suffix
    return f"Расчёт детали {report.created:%Y-%m-%d}{suffix}"


__all__ = (
    "CalcReport",
    "ReportRow",
    "ReportSection",
    "report_csv",
    "report_html",
    "report_sections",
    "suggested_filename",
    "write_csv",
    "write_pdf",
    "write_report",
)
