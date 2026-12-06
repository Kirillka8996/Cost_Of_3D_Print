"""Адаптивная вёрстка: колонки, ширины и пороги для разных экранов."""

from __future__ import annotations

from typing import Sequence

from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget
from PySide6.QtCore import Qt

from .widgets import scaled

SIDEBAR_FULL_WIDTH = 244
SIDEBAR_COMPACT_WIDTH = 78
SIDEBAR_MARGIN = 18
SIDEBAR_COMPACT_MARGIN = 8
SIDEBAR_COMPACT_BELOW = 1060
GRID_TWO_COLUMNS_ABOVE = 950
GRID_SIDE_MAX_RATIO = 0.48
MAX_CONTENT_WIDTH = 1300
MIN_CONTENT_WIDTH = 320
COLUMN_SPACING = 16


class ContentColumn(QWidget):
    """Контейнер страницы с ограниченной шириной и центрированием.

    Ширина вычисляется явно по ширине страницы: так колонка занимает всё
    доступное место, но не растягивается на огромных мониторах.
    """

    def __init__(self, parent: QWidget | None = None, max_width: int = MAX_CONTENT_WIDTH) -> None:
        super().__init__(parent)
        self._max_width = max_width
        self._applied_width = 0
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(COLUMN_SPACING)

    def set_available_width(self, width: int) -> None:
        """Задаёт ширину колонки: min(доступно, максимум)."""
        target = max(MIN_CONTENT_WIDTH, min(int(width), self._max_width))
        if target != self._applied_width:
            self._applied_width = target
            self.setFixedWidth(target)

    def add(self, widget: QWidget, stretch: int = 0) -> QWidget:
        self.box.addWidget(widget, stretch)
        return widget

    def refresh_scale(self) -> None:
        """Пересчитывает отступы колонки под текущий масштаб интерфейса."""
        self.box.setSpacing(scaled(COLUMN_SPACING))


class ResponsiveGrid(QWidget):
    """Раскладывает карточки в одну или две колонки по ширине окна.

    В широком окне карточки делятся на две колонки (правая ограничена по
    ширине), в узком — выстраиваются в одну колонку.
    """

    def __init__(
        self,
        *,
        two_columns_above: int = GRID_TWO_COLUMNS_ABOVE,
        side_max_ratio: float = GRID_SIDE_MAX_RATIO,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        self._two_columns_above = two_columns_above
        self._side_max_ratio = side_max_ratio
        self._cards: list[QWidget] = []
        self._column_hints: list[int | None] = []
        self._columns = 0

        self._left = self._make_column()
        self._right = self._make_column()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(COLUMN_SPACING)
        row.addWidget(self._left, 1)
        row.addWidget(self._right, 0)
        self._relayout(1)

    @staticmethod
    def _make_column() -> QWidget:
        column = QWidget()
        column.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(COLUMN_SPACING)
        return column

    # -- содержимое ------------------------------------------------------
    def add_card(self, card: QWidget, column: int | None = None) -> QWidget:
        """Добавляет карточку; column=0/1 задаёт колонку в широком режиме."""
        self._cards.append(card)
        self._column_hints.append(column if column in (0, 1) else None)
        self._relayout(self._columns)
        return card

    def add_cards(
        self,
        cards: Sequence[QWidget],
        columns: Sequence[int | None] | None = None,
    ) -> None:
        for index, card in enumerate(cards):
            hint = columns[index] if columns is not None and index < len(columns) else None
            self.add_card(card, hint)

    def cards(self) -> tuple[QWidget, ...]:
        return tuple(self._cards)

    def activate_layouts(self) -> None:
        """Принудительно пересчитывает раскладку карточек.

        Qt не всегда обновляет высоту карточек с переносами текста до
        первого показа окна: из-за этого поля и подсказки могут наложиться.
        """
        for card in self._cards:
            layout = card.layout()
            if layout is not None:
                layout.activate()
        for column in (self._left, self._right):
            layout = column.layout()
            if layout is not None:
                layout.activate()
        layout = self.layout()
        if layout is not None:
            layout.activate()

    def refresh_scale(self) -> None:
        """Пересчитывает отступы между колонками под текущий масштаб."""
        self.layout().setSpacing(scaled(COLUMN_SPACING))

    def columns(self) -> int:
        """Текущее число колонок: 1 или 2."""
        return self._columns

    # -- раскладка -------------------------------------------------------
    @staticmethod
    def _take(layout: QVBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)

    def _relayout(self, columns: int) -> None:
        self._take(self._left.layout())
        self._take(self._right.layout())

        if columns >= 2 and len(self._cards) > 1:
            if any(hint is not None for hint in self._column_hints):
                for card, hint in zip(self._cards, self._column_hints):
                    target = self._right if hint == 1 else self._left
                    target.layout().addWidget(card, 0, Qt.AlignTop)
            else:
                half = (len(self._cards) + 1) // 2
                for index, card in enumerate(self._cards):
                    target = self._left if index < half else self._right
                    target.layout().addWidget(card, 0, Qt.AlignTop)
            self._right.setVisible(True)
        else:
            for card in self._cards:
                self._left.layout().addWidget(card)
            self._right.setVisible(False)

        self._columns = columns if len(self._cards) > 1 else 1
        self._limit_side()

    def _limit_side(self) -> None:
        if self._columns >= 2:
            limit = int(max(360, self.width() * self._side_max_ratio))
            self._right.setMaximumWidth(limit)
        else:
            self._right.setMaximumWidth(16777215)

    def resizeEvent(self, event) -> None:  # noqa: N802 - совместимость с Qt
        super().resizeEvent(event)
        columns = 2 if self.width() >= self._two_columns_above else 1
        if len(self._cards) <= 1:
            columns = 1
        if columns != self._columns:
            self._relayout(columns)
        else:
            self._limit_side()
