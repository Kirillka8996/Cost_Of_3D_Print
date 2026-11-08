"""Страница настроек: параметры пластика, принтера, электричества и тема."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..db import SettingsStore
from ..format import NBSP, money
from ..models import THEME_DARK, THEME_LIGHT, Settings
from ..responsive import ContentColumn, ResponsiveGrid
from ..theme import current_palette
from ..widgets import (
    AmountField,
    ButtonRow,
    Card,
    Divider,
    FieldRow,
    SegmentedControl,
    SummaryRow,
    ToggleRow,
    label_block,
    scaled,
)

SAVE_DELAY_MS = 400
SCALE_LABELS = ("90 %", "100 %", "110 %", "125 %")
SCALE_VALUES = (0.9, 1.0, 1.1, 1.25)


class SettingsPage(QWidget):
    """Настройки с автоматическим сохранением в SQLite3."""

    settingsChanged = Signal(Settings)
    themeToggled = Signal(str)
    scaleToggled = Signal(float)
    statusMessage = Signal(str)

    def __init__(self, store: SettingsStore, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._store = store
        self._settings = settings
        self._loading = False

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(SAVE_DELAY_MS)
        self._save_timer.timeout.connect(self._save_now)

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

        title = QLabel("Настройки")
        title.setObjectName("pageTitle")
        column.add(title)

        subtitle = QLabel(
            "Влияют на расчёт себестоимости. Сохраняются автоматически в локальную базу SQLite."
        )
        subtitle.setObjectName("pageSubtitle")
        column.add(subtitle)

        self.grid = ResponsiveGrid()
        self.grid.add_cards(
            [
                self._build_plastic_card(),
                self._build_printer_card(),
                self._build_power_card(),
                self._build_interface_card(),
                self._build_actions(),
            ],
            columns=[0, 0, 1, 1, 1],
        )
        column.add(self.grid)

        self._load()

    # -- построение ------------------------------------------------------
    def _field(
        self,
        label: str,
        hint: str,
        suffix: str,
        max_width: int = 170,
    ) -> tuple[FieldRow, AmountField]:
        field = AmountField(suffix=suffix, placeholder="0", max_width=max_width)
        field.valueChanged.connect(self._on_field_changed)
        row = FieldRow(label, field, hint)
        return row, field

    def _build_plastic_card(self) -> Card:
        card = Card("Пластик")

        row, self.spool_price_field = self._field(
            "Цена катушки", "Сколько стоит катушка филамента", "₽"
        )
        card.add(row)

        row, self.spool_weight_field = self._field(
            "Вес катушки", "Обычно 1000 г, но бывает 750 г или 2,5 кг", "г"
        )
        card.add(row)

        card.add(Divider())
        self.plastic_summary = SummaryRow("Цена одного грамма", highlight="summaryValue")
        card.add(self.plastic_summary)
        return card

    def _build_printer_card(self) -> Card:
        card = Card("Принтер")

        row, self.amortization_field = self._field(
            "Амортизация", "Стоимость одного часа работы принтера", "₽/ч"
        )
        card.add(row)

        row, self.printer_price_field = self._field(
            "Цена принтера", "Необязательно: для расчёта амортизации", "₽"
        )
        card.add(row)

        row, self.lifetime_field = self._field(
            "Ресурс принтера", "Необязательно: сколько часов он отработает", "ч"
        )
        card.add(row)

        row, self.speed_field = self._field(
            "Средний расход пластика", "Граммов в час — для стоимости часа печати", "г/ч"
        )
        card.add(row)

        helper_row = QHBoxLayout()
        helper_row.setSpacing(8)
        calc_button = QPushButton("Рассчитать ₽/час")
        calc_button.setObjectName("linkButton")
        calc_button.setCursor(Qt.PointingHandCursor)
        calc_button.clicked.connect(self._amortization_from_lifetime)
        helper_row.addWidget(calc_button)
        helper_row.addStretch(1)
        card.add_layout(helper_row)
        return card

    def _build_power_card(self) -> Card:
        card = Card("Электричество")

        row, self.power_field = self._field(
            "Потребление принтера", "Среднее потребление во время печати", "Вт"
        )
        card.add(row)

        row, self.tariff_field = self._field(
            "Тариф", "Стоимость одного кВт·ч по вашему счётчику", "₽/кВт·ч"
        )
        card.add(row)

        card.add(Divider())
        self.power_summary = SummaryRow("Расход в час", highlight="summaryValue")
        card.add(self.power_summary)
        return card

    def _build_interface_card(self) -> Card:
        card = Card("Интерфейс")

        self.theme_row = ToggleRow(
            "Тёмная тема",
            "Переключает оформление окна: тёмное или светлое",
        )
        self.theme_row.switch.toggled.connect(self._on_theme_toggled)
        card.add(self.theme_row)

        scale_box = QVBoxLayout()
        scale_box.setSpacing(scaled(8))
        scale_box.addLayout(label_block("Масштаб интерфейса", "Размер шрифтов и отступов"))
        self.scale_control = SegmentedControl(SCALE_LABELS, current=1)
        self.scale_control.setMaxWidth(420)
        self.scale_control.currentIndexChanged.connect(self._on_scale_changed)
        scale_box.addWidget(self.scale_control)
        card.add_layout(scale_box)

        card.add(Divider())
        db_label = QLabel("Файл базы данных")
        db_label.setObjectName("summaryLabel")
        card.add(db_label)

        self.db_path_label = QLabel(str(self._store.path))
        self.db_path_label.setObjectName("dbPath")
        self.db_path_label.setWordWrap(True)
        self.db_path_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.db_path_label.setToolTip(str(self._store.path))
        card.add(self.db_path_label)
        return card

    def _build_actions(self) -> ButtonRow:
        row = ButtonRow()
        self.status_label = QLabel("")
        self.status_label.setObjectName("statusLabel")
        row.add(self.status_label)
        row.add_stretch()

        reset_button = QPushButton("Сбросить")
        reset_button.setCursor(Qt.PointingHandCursor)
        reset_button.clicked.connect(self.reset_to_defaults)
        row.add(reset_button)

        save_button = QPushButton("Сохранить сейчас")
        save_button.setObjectName("primaryButton")
        save_button.setCursor(Qt.PointingHandCursor)
        save_button.clicked.connect(self._save_now)
        row.add(save_button)
        return row

    # -- данные ----------------------------------------------------------
    def settings(self) -> Settings:
        return self._settings

    def set_settings(self, settings: Settings) -> None:
        """Обновляет модель настроек и синхронизирует элементы управления."""
        self._settings = settings
        self._sync_controls()

    def _sync_controls(self, animate: bool = True) -> None:
        """Приводит тумблер темы и масштаб к значениям из модели."""
        previous = self.theme_row.switch.blockSignals(True)
        self.theme_row.switch.setChecked(
            self._settings.theme == THEME_DARK,
            animate=animate,
        )
        self.theme_row.switch.blockSignals(previous)
        self.scale_control.setCurrentIndex(
            self._scale_index(self._settings.ui_scale),
            notify=False,
        )

    def _load(self) -> None:
        self._loading = True
        self.spool_price_field.setValue(self._settings.plastic_spool_price)
        self.spool_weight_field.setValue(self._settings.plastic_spool_weight)
        self.amortization_field.setValue(self._settings.printer_amortization_hour)
        self.printer_price_field.setValue(self._settings.printer_price)
        self.lifetime_field.setValue(self._settings.printer_lifetime_hours)
        self.speed_field.setValue(self._settings.print_speed_grams_per_hour)
        self.power_field.setValue(self._settings.printer_power_watts)
        self.tariff_field.setValue(self._settings.electricity_tariff_kwh)
        self._loading = False
        self._sync_controls(animate=False)
        self.db_path_label.setText(str(self._store.path))
        self.db_path_label.setToolTip(str(self._store.path))
        self._update_summaries()

    @staticmethod
    def _scale_index(scale: float) -> int:
        best = min(range(len(SCALE_VALUES)), key=lambda i: abs(SCALE_VALUES[i] - scale))
        return best

    def _on_scale_changed(self, index: int) -> None:
        if self._loading:
            return
        scale = SCALE_VALUES[index]
        self._settings = replace(self._settings, ui_scale=scale)
        self.settingsChanged.emit(self._settings)
        self.scaleToggled.emit(scale)
        self._save_timer.start()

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
        self._sync_column_width()

    def _read_fields(self) -> Settings:
        """Собирает настройки из полей, сохраняя остальные значения модели."""
        return replace(
            self._settings,
            plastic_spool_price=self.spool_price_field.value(),
            plastic_spool_weight=self.spool_weight_field.value(),
            printer_amortization_hour=self.amortization_field.value(),
            printer_power_watts=self.power_field.value(),
            electricity_tariff_kwh=self.tariff_field.value(),
            printer_price=self.printer_price_field.value(),
            printer_lifetime_hours=self.lifetime_field.value(),
            print_speed_grams_per_hour=self.speed_field.value(),
        )

    def _on_field_changed(self, _value: float) -> None:
        if self._loading:
            return
        self._settings = self._read_fields()
        self._update_summaries()
        self.settingsChanged.emit(self._settings)
        self._save_timer.start()

    def _on_theme_toggled(self, checked: bool) -> None:
        if self._loading:
            return
        theme = THEME_DARK if checked else THEME_LIGHT
        self._settings = replace(self._settings, theme=theme)
        self.settingsChanged.emit(self._settings)
        self.themeToggled.emit(theme)
        self._save_timer.start()

    def _amortization_from_lifetime(self) -> None:
        settings = self._read_fields()
        hourly = settings.amortization_from_lifetime()
        if hourly <= 0:
            self._show_error("Укажите цену принтера и его ресурс в часах")
            return
        self.amortization_field.setValue(hourly)
        self._show_message(f"Амортизация {money(hourly)}/ч")

    def _update_summaries(self) -> None:
        settings = self._settings
        self.plastic_summary.setValue(
            money(settings.plastic_price_per_gram()) + f"{NBSP}/г"
        )
        self.power_summary.setValue(
            money(settings.electricity_cost_per_hour()) + f"{NBSP}/ч"
        )

    # -- сохранение ------------------------------------------------------
    def _save_now(self) -> None:
        self._save_timer.stop()
        if self._loading:
            return
        self._settings = self._read_fields()
        self._store.save_settings(self._settings)
        self.settingsChanged.emit(self._settings)
        self._show_message("Настройки сохранены")

    def reset_to_defaults(self) -> None:
        defaults = self._store.reset_settings()
        self._settings = defaults
        self._load()
        self.settingsChanged.emit(defaults)
        self.themeToggled.emit(defaults.theme)
        self.scaleToggled.emit(defaults.ui_scale)
        self._show_message("Значения по умолчанию восстановлены")

    def _show_message(self, text: str) -> None:
        self.status_label.setStyleSheet("")
        self.status_label.setText(text)
        self.statusMessage.emit(text)
        QTimer.singleShot(2500, self._restore_status_style)

    def _show_error(self, text: str) -> None:
        self.status_label.setStyleSheet(f"color: {current_palette()['danger']};")
        self.status_label.setText(text)
        self.statusMessage.emit(text)
        QTimer.singleShot(2500, self._restore_status_style)

    def _restore_status_style(self) -> None:
        self.status_label.setStyleSheet("")
        self.status_label.clear()