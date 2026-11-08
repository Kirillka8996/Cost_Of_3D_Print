"""Главная страница: расчёт себестоимости и цены детали."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..calculator import apply_markup, calculate, estimate_hourly_price
from ..db import SettingsStore
from ..format import NBSP, hours_text, money, percent, price_per_gram_text
from ..models import MARKUP_CURRENCY, MARKUP_PERCENT, Settings
from ..responsive import ContentColumn, ResponsiveGrid
from ..widgets import (
    AmountField,
    Card,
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
            "Укажите расход пластика и время печати — себестоимость посчитается сразу."
        )
        subtitle.setObjectName("pageSubtitle")
        column.add(subtitle)

        self.grid = ResponsiveGrid()
        self.grid.add_card(self._build_usage_card(), column=0)
        self.grid.add_card(self._build_price_card(), column=1)
        self.grid.add_card(self._build_cost_card(), column=0)
        column.add(self.grid)

        self._load_state()

    # -- построение ------------------------------------------------------
    def _build_usage_card(self) -> Card:
        reset_button = QPushButton("Очистить")
        reset_button.setObjectName("linkButton")
        reset_button.setCursor(Qt.PointingHandCursor)
        reset_button.clicked.connect(self._reset_inputs)

        card = Card(
            "Расход материала и время",
            "Пластик считается по весу расхода, амортизация и электричество — по времени печати.",
            action=reset_button,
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
        return card

    def _build_cost_card(self) -> Card:
        card = Card("Себестоимость печати")

        self.plastic_row = SummaryRow("Пластик")
        self.printer_row = SummaryRow("Принтер (амортизация)")
        self.power_row = SummaryRow("Электричество")
        card.add(self.plastic_row)
        card.add(self.printer_row)
        card.add(self.power_row)

        self.total_panel = QFrame()
        self.total_panel.setObjectName("totalPanel")
        self._total_layout = QHBoxLayout(self.total_panel)
        self._total_layout.setContentsMargins(
            scaled(14), scaled(10), scaled(14), scaled(10)
        )
        self._total_layout.setSpacing(scaled(12))
        total_label = QLabel("Итого себестоимость")
        total_label.setObjectName("totalLabel")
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

        self.price_block = PriceBlock()
        card.add(self.price_block)

        self.markup_row = MetricTile("Наценка")
        self.markup_percent_row = MetricTile("Наценка, %")
        self.margin_row = MetricTile("Рентабельность")
        self.per_gram_row = MetricTile("Цена за грамм")
        self._metrics_grid = QGridLayout()
        self._metrics_grid.setHorizontalSpacing(scaled(10))
        self._metrics_grid.setVerticalSpacing(scaled(10))
        self._metrics_grid.addWidget(self.markup_row, 0, 0)
        self._metrics_grid.addWidget(self.markup_percent_row, 0, 1)
        self._metrics_grid.addWidget(self.margin_row, 1, 0)
        self._metrics_grid.addWidget(self.per_gram_row, 1, 1)
        card.add_layout(self._metrics_grid)
        return card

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

    def refresh_scale(self) -> None:
        """Пересчитывает отступы страницы под текущий масштаб интерфейса."""
        self._page_layout.setContentsMargins(
            scaled(30), scaled(26), scaled(30), scaled(30)
        )
        self._page_layout.setSpacing(scaled(16))
        self._usage_row.setSpacing(scaled(20))
        self._time_row.setSpacing(scaled(10))
        self._toggle_row.setSpacing(scaled(12))
        self._metrics_grid.setHorizontalSpacing(scaled(10))
        self._metrics_grid.setVerticalSpacing(scaled(10))
        self._total_layout.setContentsMargins(
            scaled(14), scaled(10), scaled(14), scaled(10)
        )
        self._total_layout.setSpacing(scaled(12))
        self._sync_column_width()

    # -- данные ----------------------------------------------------------
    def apply_settings(self, settings: Settings) -> None:
        self._settings = settings
        self._recalculate()

    def grams(self) -> float:
        return self.grams_field.value()

    def hours(self) -> float:
        return self.hours_field.value() + self.minutes_field.value() / 60.0

    def _on_mode_changed(self, index: int) -> None:
        self.markup_field.setSuffix("%" if index == 0 else f"{NBSP}₽")
        self.markup_field.setPlaceholderText("0")
        self._recalculate()

    # -- расчёт ----------------------------------------------------------
    def _recalculate(self) -> None:
        settings = self._settings
        grams = self.grams()
        hours = self.hours()
        breakdown = calculate(grams, hours, settings)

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
        self.total_value.setText(money(breakdown.total_cost))

        if breakdown.total_cost > 0:
            self.cost_hint.setText(
                f"≈ {money(breakdown.cost_per_gram)} за грамм"
                f"  ·  {money(breakdown.cost_per_hour)} за {hours_text(hours)} печати"
            )
        else:
            self.cost_hint.setText("Введите расход пластика, чтобы увидеть себестоимость.")

        is_percent = self.markup_mode.currentIndex() == 0
        markup_value = self.markup_field.value()
        markup = apply_markup(
            breakdown.total_cost,
            markup_value,
            MARKUP_PERCENT if is_percent else MARKUP_CURRENCY,
            grams=grams,
        )

        if breakdown.total_cost > 0:
            self.markup_row.setValue(money(markup.markup_amount))
            self.markup_percent_row.setValue(percent(markup.markup_percent))
            self.margin_row.setValue(percent(markup.margin))
            self.per_gram_row.setValue(price_per_gram_text(markup.price_per_gram))

            hint_parts = [f"себестоимость {money(breakdown.total_cost)}"]
            if markup.markup_amount > 0:
                hint_parts.append(f"наценка {money(markup.markup_amount)}")
            hint_parts.append(f"{money(estimate_hourly_price(settings))} за час печати")
            self.price_block.setValue(
                money(markup.final_price), "  ·  ".join(hint_parts)
            )
        else:
            # Пустой ввод не должен выглядеть как настоящая цена «0,00 ₽».
            self.markup_row.setValue("—")
            self.markup_percent_row.setValue("—")
            self.margin_row.setValue("—")
            self.per_gram_row.setValue("—")
            self.price_block.setValue(
                "—",
                "Введите расход пластика, чтобы увидеть цену",
                empty=True,
            )

        self._save_state()

    def _reset_inputs(self) -> None:
        self._loading = True
        self.grams_field.clear()
        self.hours_field.clear()
        self.minutes_field.clear()
        self.markup_field.clear()
        self._loading = False
        self._recalculate()

    # -- сохранение состояния -------------------------------------------
    def _load_state(self) -> None:
        state = self._store.load_state().get(STATE_KEY, {})
        self._loading = True
        self.grams_field.setValue(state.get("grams", 0.0))
        self.hours_field.setValue(state.get("hours", 0.0))
        self.minutes_field.setValue(state.get("minutes", 0.0))
        self.markup_field.setValue(state.get("markup_value", 0.0))
        mode = state.get("markup_mode", MARKUP_PERCENT)
        self.markup_mode.setCurrentIndex(1 if mode == MARKUP_CURRENCY else 0)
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
                    "markup_value": self.markup_field.value(),
                    "markup_mode": MARKUP_CURRENCY
                    if self.markup_mode.currentIndex() == 1
                    else MARKUP_PERCENT,
                }
            }
        )