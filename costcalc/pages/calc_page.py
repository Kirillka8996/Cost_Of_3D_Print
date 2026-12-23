"""Главная страница: расчёт себестоимости и цены детали."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, QTimer
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..calculator import (
    apply_discount,
    apply_markup,
    calculate,
    estimate_hourly_price,
    estimate_print_hours,
    margin_percent,
    profit_amount,
)
from ..db import SettingsStore
from ..export import CalcReport, suggested_filename, write_report
from ..format import NBSP, grams_text, hours_text, money, percent, price_per_gram_text
from ..models import MARKUP_CURRENCY, MARKUP_PERCENT, Settings
from ..responsive import ContentColumn, ResponsiveGrid
from ..theme import current_palette
from ..widgets import (
    AmountField,
    ButtonRow,
    Card,
    ConfirmButton,
    MetricTile,
    PriceBlock,
    SegmentedControl,
    SummaryRow,
    scaled,
)

STATE_KEY = "calc"

MARKUP_LABELS = ("В процентах", "В рублях")


class CalcPage(QWidget):
    """Ввод расхода пластика и времени печати, расчёт цены."""

    def __init__(self, store: SettingsStore, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._store = store
        self._settings = settings
        self._loading = False
        self._last_report: CalcReport | None = None
        self._export_dir = self._default_export_dir()
        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.setInterval(2500)
        self._status_timer.timeout.connect(self._clear_export_status)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QScrollArea.NoFrame)
        outer.addWidget(scroll)

        content = QWidget()
        content.setObjectName("root")
        scroll.setWidget(content)
        self._content = content

        layout = QVBoxLayout(content)
        self._page_layout = layout
        layout.setContentsMargins(scaled(30), scaled(26), scaled(30), scaled(30))
        layout.setSpacing(scaled(16))

        column = ContentColumn()
        self._column = column
        layout.addWidget(column, 0, Qt.AlignHCenter)
        layout.addStretch(1)

        title = QLabel("Расчёт детали")
        title.setObjectName("pageTitle")
        column.add(title)

        subtitle = QLabel(
            "Укажите расход пластика и время печати — себестоимость посчитается сразу. "
            "Количество деталей, партии, доставка, прочие расходы и скидка помогут "
            "посчитать оптовый заказ."
        )
        subtitle.setObjectName("pageSubtitle")
        column.add(subtitle)

        self.grid = ResponsiveGrid()
        self.grid.add_card(self._build_usage_card(), column=0)
        self.grid.add_card(self._build_price_card(), column=1)
        self.grid.add_card(self._build_cost_card(), column=0)
        column.add(self.grid)

        self.export_row = self._build_export_row()
        column.add(self.export_row)

        self._load_state()
        self._activate_layouts()

    # -- построение ------------------------------------------------------
    def _build_usage_card(self) -> Card:
        self.reset_button = ConfirmButton("Очистить")
        self.reset_button.setObjectName("linkButton")
        self.reset_button.setCursor(Qt.PointingHandCursor)
        self.reset_button.confirmed.connect(self._reset_inputs)

        card = Card(
            "Расход материала и время",
            "Пластик считается по весу расхода, амортизация и электричество — по времени "
            "печати. Расход и время указывайте на одну деталь — количество деталей в партии "
            "и число партий их умножат.",
            action=self.reset_button,
        )

        row = QHBoxLayout()
        self._usage_row = row
        row.setSpacing(scaled(20))

        grams_box = QVBoxLayout()
        grams_box.setSpacing(scaled(6))
        grams_label = QLabel("Потрачено пластика")
        grams_label.setObjectName("fieldLabel")
        grams_box.addWidget(grams_label)
        self.grams_field = AmountField(suffix="г", placeholder="0", large=True, max_width=210)
        self.grams_field.valueChanged.connect(self._recalculate)
        grams_box.addWidget(self.grams_field)

        self.grams_hint = QLabel("")
        self.grams_hint.setObjectName("cardHint")
        self.grams_hint.setWordWrap(True)
        grams_box.addWidget(self.grams_hint)
        row.addLayout(grams_box)

        time_box = QVBoxLayout()
        time_box.setSpacing(scaled(6))
        time_label = QLabel("Время печати")
        time_label.setObjectName("fieldLabel")
        time_box.addWidget(time_label)
        time_row = QHBoxLayout()
        self._time_row = time_row
        time_row.setSpacing(scaled(10))
        self.hours_field = AmountField(suffix="ч", placeholder="0", max_width=120)
        self.minutes_field = AmountField(suffix="мин", placeholder="00", max_width=130)
        self.hours_field.valueChanged.connect(self._recalculate)
        self.minutes_field.valueChanged.connect(self._recalculate)
        time_row.addWidget(self.hours_field)
        time_row.addWidget(self.minutes_field)
        time_box.addLayout(time_row)
        row.addLayout(time_box)
        row.addStretch(1)
        card.add_layout(row)

        quantity_row = QHBoxLayout()
        self._quantity_row = quantity_row
        quantity_row.setSpacing(scaled(12))

        quantity_box = QVBoxLayout()
        quantity_box.setSpacing(scaled(6))
        quantity_label = QLabel("Количество деталей в партии")
        quantity_label.setObjectName("fieldLabel")
        quantity_box.addWidget(quantity_label)
        self.quantity_field = AmountField(suffix="шт", placeholder="1", max_width=150)
        self.quantity_field.setToolTip(
            "Сколько одинаковых деталей в одной партии: расход и время умножатся на это число."
        )
        self.quantity_field.valueChanged.connect(self._recalculate)
        quantity_box.addWidget(self.quantity_field)
        quantity_row.addLayout(quantity_box)

        batches_box = QVBoxLayout()
        batches_box.setSpacing(scaled(6))
        batches_label = QLabel("Количество партий")
        batches_label.setObjectName("fieldLabel")
        batches_box.addWidget(batches_label)
        self.batches_field = AmountField(suffix="шт", placeholder="1", max_width=150)
        self.batches_field.setToolTip(
            "Сколько одинаковых партий нужно посчитать: доставка и прочие расходы "
            "указаны на одну партию и тоже умножатся на это число."
        )
        self.batches_field.valueChanged.connect(self._recalculate)
        batches_box.addWidget(self.batches_field)
        quantity_row.addLayout(batches_box)
        quantity_row.addStretch(1)
        card.add_layout(quantity_row)

        self.quantity_hint = QLabel("")
        self.quantity_hint.setObjectName("cardHint")
        self.quantity_hint.setWordWrap(True)
        card.add(self.quantity_hint)
        return card

    def _build_cost_card(self) -> Card:
        card = Card("Себестоимость печати")

        expenses_row = QHBoxLayout()
        self._expenses_row = expenses_row
        expenses_row.setSpacing(scaled(12))

        delivery_box = QVBoxLayout()
        delivery_box.setSpacing(scaled(6))
        delivery_label = QLabel("Доставка")
        delivery_label.setObjectName("fieldLabel")
        delivery_box.addWidget(delivery_label)
        self.delivery_field = AmountField(
            suffix=f"{NBSP}₽", placeholder="0", max_width=150
        )
        self.delivery_field.setToolTip(
            "Стоимость доставки на одну партию: умножается на количество партий, "
            "но не на количество деталей."
        )
        self.delivery_field.valueChanged.connect(self._recalculate)
        delivery_box.addWidget(self.delivery_field)
        expenses_row.addLayout(delivery_box)

        other_box = QVBoxLayout()
        other_box.setSpacing(scaled(6))
        other_label = QLabel("Прочие расходы")
        other_label.setObjectName("fieldLabel")
        other_box.addWidget(other_label)
        self.other_field = AmountField(
            suffix=f"{NBSP}₽", placeholder="0", max_width=170
        )
        self.other_field.setToolTip(
            "Прочие расходы на одну партию: умножаются на количество партий, "
            "но не на количество деталей."
        )
        self.other_field.valueChanged.connect(self._recalculate)
        other_box.addWidget(self.other_field)
        expenses_row.addLayout(other_box)
        expenses_row.addStretch(1)
        card.add_layout(expenses_row)

        self.plastic_row = SummaryRow("Пластик")
        self.printer_row = SummaryRow("Принтер (амортизация)")
        self.power_row = SummaryRow("Электричество")
        self.delivery_row = SummaryRow("Доставка")
        self.other_row = SummaryRow("Прочие расходы")
        card.add(self.plastic_row)
        card.add(self.printer_row)
        card.add(self.power_row)
        card.add(self.delivery_row)
        card.add(self.other_row)

        self.total_panel = QFrame()
        self.total_panel.setObjectName("totalPanel")
        self._total_layout = QHBoxLayout(self.total_panel)
        self._total_layout.setContentsMargins(
            scaled(14), scaled(10), scaled(14), scaled(10)
        )
        self._total_layout.setSpacing(scaled(12))
        total_label = QLabel("Итого себестоимость")
        total_label.setObjectName("totalLabel")
        self.total_label = total_label
        self._total_layout.addWidget(total_label)
        self._total_layout.addStretch(1)
        self.total_value = QLabel("0 ₽")
        self.total_value.setObjectName("totalValue")
        self.total_value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._total_layout.addWidget(self.total_value)
        card.add(self.total_panel)

        self.cost_hint = QLabel("")
        self.cost_hint.setObjectName("cardHint")
        card.add(self.cost_hint)
        return card

    def _build_price_card(self) -> Card:
        card = Card("Наценка и цена для клиента")

        self._toggle_row = QHBoxLayout()
        self._toggle_row.setSpacing(scaled(12))
        self.markup_mode = SegmentedControl(MARKUP_LABELS, current=0)
        self.markup_mode.setMaxWidth(280)
        self.markup_mode.currentIndexChanged.connect(self._on_mode_changed)
        self._toggle_row.addWidget(self.markup_mode)

        self.markup_field = AmountField(suffix="%", placeholder="0", max_width=150)
        self.markup_field.valueChanged.connect(self._recalculate)
        self._toggle_row.addWidget(self.markup_field)
        self._toggle_row.addStretch(1)
        card.add_layout(self._toggle_row)

        discount_box = QVBoxLayout()
        discount_box.setSpacing(scaled(6))
        discount_label = QLabel("Скидка")
        discount_label.setObjectName("fieldLabel")
        discount_box.addWidget(discount_label)
        self._discount_row = QHBoxLayout()
        self._discount_row.setSpacing(scaled(10))
        self.discount_mode = SegmentedControl(MARKUP_LABELS, current=0)
        self.discount_mode.setMaxWidth(280)
        self.discount_mode.setToolTip(
            "Скидка считается от цены с наценкой и уменьшает итоговую сумму заказа."
        )
        self.discount_mode.currentIndexChanged.connect(self._on_discount_mode_changed)
        self._discount_row.addWidget(self.discount_mode)
        self.discount_field = AmountField(suffix="%", placeholder="0", max_width=150)
        self.discount_field.setToolTip(
            "Скидка считается от цены с наценкой и уменьшает итоговую сумму заказа."
        )
        self.discount_field.valueChanged.connect(self._recalculate)
        self._discount_row.addWidget(self.discount_field)
        self._discount_row.addStretch(1)
        discount_box.addLayout(self._discount_row)
        card.add_layout(discount_box)

        self.price_block = PriceBlock()
        card.add(self.price_block)

        self.markup_row = MetricTile("Наценка")
        self.markup_percent_row = MetricTile("Наценка, %")
        self.margin_row = MetricTile("Рентабельность")
        self.discount_row = MetricTile("Сумма скидки")
        self.unit_price_row = MetricTile("Цена за деталь")
        self.per_gram_row = MetricTile("Цена за грамм")
        self.revenue_row = MetricTile("Выручка")
        self.profit_row = MetricTile("Заработок")
        self._metrics_grid = QGridLayout()
        self._metrics_grid.setHorizontalSpacing(scaled(10))
        self._metrics_grid.setVerticalSpacing(scaled(10))
        self._metrics_grid.addWidget(self.markup_row, 0, 0)
        self._metrics_grid.addWidget(self.markup_percent_row, 0, 1)
        self._metrics_grid.addWidget(self.margin_row, 1, 0)
        self._metrics_grid.addWidget(self.discount_row, 1, 1)
        self._metrics_grid.addWidget(self.unit_price_row, 2, 0)
        self._metrics_grid.addWidget(self.per_gram_row, 2, 1)
        self._metrics_grid.addWidget(self.revenue_row, 3, 0)
        self._metrics_grid.addWidget(self.profit_row, 3, 1)
        card.add_layout(self._metrics_grid)
        return card

    def _build_export_row(self) -> ButtonRow:
        row = ButtonRow()

        self.export_status = QLabel("")
        self.export_status.setObjectName("statusLabel")
        self.export_status.setWordWrap(True)
        row.add(self.export_status)
        row.add_stretch()

        self.export_button = QPushButton("Сохранить в файл")
        self.export_button.setObjectName("primaryButton")
        self.export_button.setCursor(Qt.PointingHandCursor)
        self.export_button.setToolTip(
            "Полный расчёт детали в PDF или CSV. Сочетание клавиш: Ctrl+E"
        )
        self.export_button.setShortcut("Ctrl+E")
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(self._export_report)
        row.add(self.export_button)
        return row

    # -- адаптация под ширину окна ---------------------------------------
    def _sync_column_width(self) -> None:
        """Ширина колонки: вся доступная, но не больше максимальной."""
        self.sync_content_width(self.width())

    def sync_content_width(self, window_width: int) -> None:
        """Пересчитывает ширину контент-колонки по ширине окна."""
        margins = self._page_layout.contentsMargins()
        self._column.set_available_width(window_width - margins.left() - margins.right())

    def resizeEvent(self, event) -> None:  # noqa: N802 - совместимость с Qt
        super().resizeEvent(event)
        self._sync_column_width()

    def _activate_layouts(self) -> None:
        """Пересчитывает высоты карточек после изменения их содержимого."""
        self.grid.activate_layouts()
        self._column.box.activate()
        layout = self._content.layout()
        if layout is not None:
            layout.activate()

    def refresh_scale(self) -> None:
        """Пересчитывает отступы страницы под текущий масштаб интерфейса."""
        self._page_layout.setContentsMargins(
            scaled(30), scaled(26), scaled(30), scaled(30)
        )
        self._page_layout.setSpacing(scaled(16))
        self._usage_row.setSpacing(scaled(20))
        self._time_row.setSpacing(scaled(10))
        self._quantity_row.setSpacing(scaled(12))
        self._toggle_row.setSpacing(scaled(12))
        self._discount_row.setSpacing(scaled(10))
        self._expenses_row.setSpacing(scaled(12))
        self._metrics_grid.setHorizontalSpacing(scaled(10))
        self._metrics_grid.setVerticalSpacing(scaled(10))
        self._total_layout.setContentsMargins(
            scaled(14), scaled(10), scaled(14), scaled(10)
        )
        self._total_layout.setSpacing(scaled(12))
        self._sync_column_width()
        self._activate_layouts()

    # -- данные ----------------------------------------------------------
    def apply_settings(self, settings: Settings) -> None:
        self._settings = settings
        self._recalculate()

    def grams(self) -> float:
        return self.grams_field.value()

    def hours(self) -> float:
        return self.hours_field.value() + self.minutes_field.value() / 60.0

    def quantity(self) -> int:
        """Количество деталей в одной партии: минимум одна."""
        return max(1, int(round(self.quantity_field.value())))

    def batches(self) -> int:
        """Количество партий: минимум одна."""
        return max(1, int(round(self.batches_field.value())))

    def discount(self) -> float:
        return self.discount_field.value()

    def _update_quantity_hint(self, grams: float, hours: float) -> None:
        """Показывает вес и время партии и всего заказа, если их больше одного."""
        quantity = self.quantity()
        batches = self.batches()
        lines = []
        if quantity > 1 or batches > 1:
            lines.append(
                f"Партия: {grams_text(grams * quantity)}"
                f"  ·  {hours_text(hours * quantity)}"
            )
        if batches > 1:
            total_quantity = quantity * batches
            lines.append(
                f"Всего: {total_quantity} шт"
                f"  ·  {grams_text(grams * total_quantity)}"
                f"  ·  {hours_text(hours * total_quantity)}"
            )
        self.quantity_hint.setText("\n".join(lines))

    def _update_grams_hint(self, grams: float) -> None:
        """Показывает оценку времени печати по весу и скорости из настроек."""
        if grams <= 0:
            self.grams_hint.setText("")
            return
        estimated = estimate_print_hours(grams, self._settings)
        if estimated is None:
            self.grams_hint.setText(
                "Укажите средний расход пластика в настройках — "
                "покажем оценку времени."
            )
            return
        speed = self._settings.print_speed_grams_per_hour
        speed_text = f"{speed:g}".replace(".", ",")
        self.grams_hint.setText(
            f"≈ {hours_text(estimated)} при {speed_text}{NBSP}г/ч"
        )

    def _on_mode_changed(self, index: int) -> None:
        self.markup_field.setSuffix("%" if index == 0 else f"{NBSP}₽")
        self.markup_field.setPlaceholderText("0")
        self._recalculate()

    def _on_discount_mode_changed(self, index: int) -> None:
        self.discount_field.setSuffix("%" if index == 0 else f"{NBSP}₽")
        self.discount_field.setPlaceholderText("0")
        self._recalculate()

    # -- расчёт ----------------------------------------------------------
    def _recalculate(self) -> None:
        settings = self._settings
        grams = self.grams()
        hours = self.hours()
        quantity = self.quantity()
        batches = self.batches()
        delivery_cost = self.delivery_field.value()
        other_costs = self.other_field.value()
        discount_value = self.discount()
        self._update_grams_hint(grams)
        self._update_quantity_hint(grams, hours)
        breakdown = calculate(
            grams,
            hours,
            settings,
            quantity=quantity,
            delivery_cost=delivery_cost,
            other_costs=other_costs,
            batches=batches,
        )

        price_per_gram = settings.plastic_price_per_gram()
        self.plastic_row.setValue(
            f"{money(breakdown.plastic_cost)}{NBSP}· {money(price_per_gram)}/г"
        )
        self.printer_row.setValue(
            f"{money(breakdown.amortization_cost)}"
            f"{NBSP}· {money(settings.printer_amortization_hour, 0)}/ч"
        )
        self.power_row.setValue(
            f"{money(breakdown.electricity_cost)}"
            f"{NBSP}· {money(settings.electricity_cost_per_hour())}/ч"
        )
        self.delivery_row.setValue(money(breakdown.delivery_cost))
        self.other_row.setValue(money(breakdown.other_costs))
        self.total_value.setText(money(breakdown.total_cost))
        if batches > 1:
            self.total_label.setText(
                f"Итого себестоимость за партию ({quantity}{NBSP}шт)"
            )
        else:
            self.total_label.setText(
                "Итого себестоимость"
                if quantity <= 1
                else f"Итого себестоимость за {quantity} шт"
            )

        if breakdown.total_cost > 0:
            cost_parts = []
            if quantity > 1:
                cost_parts.append(f"{money(breakdown.unit_cost)} за деталь")
            if breakdown.plastic_grams > 0:
                cost_parts.append(f"≈ {money(breakdown.cost_per_gram)} за грамм")
            if breakdown.hours > 0:
                cost_parts.append(
                    f"{money(breakdown.cost_per_hour)} за {hours_text(hours)} печати"
                )
            if batches > 1:
                cost_parts.append(
                    f"{money(breakdown.total_batches_cost)} за все партии"
                )
            self.cost_hint.setText("  ·  ".join(cost_parts))
        else:
            self.cost_hint.setText("Введите расход пластика, чтобы увидеть себестоимость.")

        is_percent = self.markup_mode.currentIndex() == 0
        markup_value = self.markup_field.value()
        markup = apply_markup(
            breakdown.total_cost,
            markup_value,
            MARKUP_PERCENT if is_percent else MARKUP_CURRENCY,
            grams=breakdown.plastic_grams,
        )
        discount_is_percent = self.discount_mode.currentIndex() == 0
        discount = apply_discount(
            markup.final_price,
            discount_value,
            MARKUP_PERCENT if discount_is_percent else MARKUP_CURRENCY,
        )

        revenue = discount.final_price * batches
        profit = profit_amount(breakdown.total_batches_cost, revenue)

        if batches > 1:
            self.price_block.label.setText(
                "Цена для клиента за партию"
                if quantity <= 1
                else f"Цена для клиента за партию ({quantity}{NBSP}шт)"
            )
            self.markup_row.label.setText("Наценка за партию")
            self.discount_row.label.setText("Сумма скидки за партию")
            self.revenue_row.label.setText("Выручка за все партии")
            self.profit_row.label.setText("Заработок за все партии")
        else:
            self.price_block.label.setText(
                "Цена для клиента"
                if quantity <= 1
                else f"Цена для клиента за {quantity} шт"
            )
            self.markup_row.label.setText("Наценка")
            self.discount_row.label.setText("Сумма скидки")
            self.revenue_row.label.setText("Выручка")
            self.profit_row.label.setText("Заработок")

        if breakdown.total_cost > 0:
            unit_price = discount.final_price / quantity
            self.markup_row.setValue(money(markup.markup_amount))
            self.markup_percent_row.setValue(percent(markup.markup_percent))
            self.margin_row.setValue(
                percent(margin_percent(breakdown.total_cost, discount.final_price))
            )
            self.discount_row.setValue(
                money(discount.discount_amount) if discount.discount_amount > 0 else "—"
            )
            self.unit_price_row.setValue(money(unit_price))
            self.per_gram_row.setValue(
                price_per_gram_text(
                    discount.final_price / breakdown.plastic_grams
                    if breakdown.plastic_grams > 0
                    else 0.0
                )
            )
            self.revenue_row.setValue(money(revenue))
            self.profit_row.setValue(money(profit))

            hint_parts = []
            if quantity > 1:
                hint_parts.append(f"{quantity} шт · {money(unit_price)} за деталь")
            if batches > 1:
                hint_parts.append(f"все партии: {money(revenue)}")
            cost_word = " партии" if batches > 1 else ""
            hint_parts.append(
                f"себестоимость{cost_word} {money(breakdown.total_cost)}"
            )
            if markup.markup_amount > 0:
                hint_parts.append(f"наценка {money(markup.markup_amount)}")
            if discount.discount_amount > 0:
                hint_parts.append(
                    f"скидка {percent(discount.discount_percent)}"
                    f" (−{money(discount.discount_amount)})"
                )
            hint_parts.append(f"{money(estimate_hourly_price(settings))} за час печати")
            self.price_block.setValue(
                money(discount.final_price), "  ·  ".join(hint_parts)
            )
        else:
            # Пустой ввод не должен выглядеть как настоящая цена «0,00 ₽».
            for tile in (
                self.markup_row,
                self.markup_percent_row,
                self.margin_row,
                self.discount_row,
                self.unit_price_row,
                self.per_gram_row,
                self.revenue_row,
                self.profit_row,
            ):
                tile.setValue("—")
            self.price_block.setValue(
                "—",
                "Введите расход пластика, чтобы увидеть цену",
                empty=True,
            )

        self._last_report = CalcReport(
            grams=grams,
            hours=hours,
            quantity=quantity,
            batches=batches,
            markup_value=markup_value,
            markup_mode=MARKUP_PERCENT if is_percent else MARKUP_CURRENCY,
            discount_value=discount_value,
            discount_mode=(
                MARKUP_PERCENT if discount_is_percent else MARKUP_CURRENCY
            ),
            delivery_cost=delivery_cost,
            other_costs=other_costs,
            settings=settings,
        )
        self.export_button.setEnabled(self._last_report.has_data)

        self._save_state()

    def _reset_inputs(self) -> None:
        self._loading = True
        self.grams_field.clear()
        self.hours_field.clear()
        self.minutes_field.clear()
        self.delivery_field.clear()
        self.other_field.clear()
        self.markup_field.clear()
        self.discount_field.clear()
        self.quantity_field.setValue(1)
        self.batches_field.setValue(1)
        self._loading = False
        self._recalculate()

    # -- экспорт расчёта -------------------------------------------------
    @staticmethod
    def _default_export_dir() -> Path:
        """Папка «Документы», если она есть, иначе домашняя."""
        location = QStandardPaths.writableLocation(
            QStandardPaths.DocumentsLocation
        )
        candidate = Path(location) if location else Path.home()
        return candidate if candidate.is_dir() else Path.home()

    @staticmethod
    def _with_suffix(path: Path, selected_filter: str) -> Path:
        """Дописывает расширение, если пользователь его не ввёл."""
        if path.suffix.lower() in (".pdf", ".csv"):
            return path
        suffix = ".csv" if "CSV" in selected_filter.upper() else ".pdf"
        return path.with_name(path.name + suffix)

    def _export_report(self) -> None:
        report = self._report_for_export()
        if report is None:
            self._show_export_status("Сначала укажите расход пластика", error=True)
            return

        default_path = Path(self._export_dir) / suggested_filename(report)
        path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Сохранить расчёт детали",
            str(default_path),
            "PDF-отчёт (*.pdf);;Таблица CSV (*.csv)",
            "PDF-отчёт (*.pdf)",
        )
        if not path:
            return
        self.save_report(self._with_suffix(Path(path), selected_filter))

    def _report_for_export(self) -> CalcReport | None:
        """Актуальный снимок расчёта с датой на момент сохранения."""
        report = self._last_report
        if report is None or not report.has_data:
            return None
        return replace(report, created=datetime.now())

    def save_report(self, path: str | Path) -> Path | None:
        """Сохраняет текущий расчёт в файл и показывает статус."""
        report = self._report_for_export()
        if report is None:
            self._show_export_status("Сначала укажите расход пластика", error=True)
            return None

        target = Path(path)
        try:
            write_report(target, report)
        except (OSError, ValueError) as error:
            self._show_export_status(f"Не удалось сохранить файл: {error}", error=True)
            return None

        self._export_dir = target.parent
        self._save_state()
        self._show_export_status(f"Сохранено: {target.name}")
        self.export_status.setToolTip(str(target))
        return target

    def _show_export_status(self, text: str, error: bool = False) -> None:
        self._status_timer.stop()
        palette = current_palette()
        color = palette["danger"] if error else palette["success"]
        self.export_status.setStyleSheet(f"color: {color};")
        self.export_status.setText(text)
        self.export_status.setToolTip("")
        self._status_timer.start()

    def _clear_export_status(self) -> None:
        self.export_status.setStyleSheet("")
        self.export_status.clear()
        self.export_status.setToolTip("")

    # -- сохранение состояния -------------------------------------------
    def _load_state(self) -> None:
        state = self._store.load_state().get(STATE_KEY, {})
        self._loading = True
        export_dir = state.get("export_dir")
        if isinstance(export_dir, str) and export_dir.strip():
            candidate = Path(export_dir)
            if candidate.is_dir():
                self._export_dir = candidate
        self.grams_field.setValue(state.get("grams", 0.0))
        self.hours_field.setValue(state.get("hours", 0.0))
        self.minutes_field.setValue(state.get("minutes", 0.0))
        self.quantity_field.setValue(state.get("quantity", 1) or 1)
        self.batches_field.setValue(state.get("batches", 1) or 1)
        self.delivery_field.setValue(state.get("delivery_cost", 0.0))
        self.other_field.setValue(state.get("other_costs", 0.0))
        self.markup_field.setValue(state.get("markup_value", 0.0))
        self.discount_field.setValue(
            state.get("discount_value", state.get("discount", 0.0))
        )
        mode = state.get("markup_mode", MARKUP_PERCENT)
        self.markup_mode.setCurrentIndex(1 if mode == MARKUP_CURRENCY else 0)
        discount_mode = state.get("discount_mode", MARKUP_PERCENT)
        self.discount_mode.setCurrentIndex(
            1 if discount_mode == MARKUP_CURRENCY else 0
        )
        self._loading = False
        self._recalculate()

    def _save_state(self) -> None:
        if self._loading:
            return
        self._store.save_state(
            {
                STATE_KEY: {
                    "grams": self.grams(),
                    "hours": self.hours_field.value(),
                    "minutes": self.minutes_field.value(),
                    "quantity": self.quantity(),
                    "batches": self.batches(),
                    "delivery_cost": self.delivery_field.value(),
                    "other_costs": self.other_field.value(),
                    "markup_value": self.markup_field.value(),
                    "markup_mode": MARKUP_CURRENCY
                    if self.markup_mode.currentIndex() == 1
                    else MARKUP_PERCENT,
                    "discount_value": self.discount(),
                    "discount_mode": MARKUP_CURRENCY
                    if self.discount_mode.currentIndex() == 1
                    else MARKUP_PERCENT,
                    "export_dir": str(self._export_dir),
                }
            }
        )