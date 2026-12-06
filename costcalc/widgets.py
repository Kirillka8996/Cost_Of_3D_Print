"""Переиспользуемые виджеты: карточки, поля ввода, тумблеры, переключатели."""

from __future__ import annotations

from typing import Sequence

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .models import parse_number
from .theme import box_scale, current_palette, current_scale


def scaled(value: float) -> int:
    """Масштабирует отступ под текущий масштаб интерфейса."""
    return max(1, round(value * box_scale()))


def _blend_color(start: QColor, end: QColor, progress: float) -> QColor:
    """Смешивает два цвета: 0 — start, 1 — end."""
    progress = max(0.0, min(1.0, float(progress)))
    return QColor(
        round(start.red() + (end.red() - start.red()) * progress),
        round(start.green() + (end.green() - start.green()) * progress),
        round(start.blue() + (end.blue() - start.blue()) * progress),
        round(start.alpha() + (end.alpha() - start.alpha()) * progress),
    )


class Divider(QFrame):
    """Тонкая горизонтальная линия."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("divider")
        self.setFrameShape(QFrame.HLine)
        self.setFixedHeight(1)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)


class Card(QFrame):
    """Карточка с заголовком и контейнером для содержимого."""

    def __init__(
        self,
        title: str = "",
        hint: str = "",
        accent: bool = False,
        action: QWidget | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("cardAccent" if accent else "card")
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        self._header: QHBoxLayout | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(scaled(20), scaled(18), scaled(20), scaled(20))
        outer.setSpacing(scaled(6))

        if title:
            self.title_label = QLabel(title)
            self.title_label.setObjectName("cardTitle")
            if action is None:
                outer.addWidget(self.title_label)
            else:
                self._header = QHBoxLayout()
                self._header.setContentsMargins(0, 0, 0, 0)
                self._header.setSpacing(scaled(8))
                self._header.addWidget(self.title_label, 1)
                self._header.addWidget(action, 0, Qt.AlignTop)
                outer.addLayout(self._header)
        if hint:
            self.hint_label = QLabel(hint)
            self.hint_label.setObjectName("cardHint")
            self.hint_label.setWordWrap(True)
            outer.addWidget(self.hint_label)

        self.content = QVBoxLayout()
        self.content.setContentsMargins(0, scaled(6), 0, 0)
        self.content.setSpacing(scaled(12))
        outer.addLayout(self.content)

    def add(self, widget: QWidget, stretch: int = 0) -> QWidget:
        self.content.addWidget(widget, stretch)
        return widget

    def add_layout(self, layout: QHBoxLayout | QVBoxLayout) -> None:
        self.content.addLayout(layout)

    def add_stretch(self) -> None:
        self.content.addStretch(1)

    def refresh_scale(self) -> None:
        """Пересчитывает отступы карточки под текущий масштаб интерфейса."""
        layout = self.layout()
        if layout is not None:
            layout.setContentsMargins(scaled(20), scaled(18), scaled(20), scaled(20))
            layout.setSpacing(scaled(6))
        self.content.setContentsMargins(0, scaled(6), 0, 0)
        self.content.setSpacing(scaled(12))
        if self._header is not None:
            self._header.setSpacing(scaled(8))


class AmountField(QFrame):
    """Поле ввода числа с подписью единицы измерения."""

    valueChanged = Signal(float)

    def __init__(
        self,
        suffix: str = "",
        placeholder: str = "0",
        large: bool = False,
        max_width: int | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("amountFieldLarge" if large else "amountField")
        self.setProperty("focused", False)
        self._value = 0.0
        self._suffix = suffix
        self._placeholder = placeholder
        self._large = large

        layout = QHBoxLayout(self)
        self._layout = layout
        layout.setContentsMargins(0, 0, scaled(12), 0)
        layout.setSpacing(scaled(6))

        self.edit = QLineEdit()
        self.edit.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.edit.setPlaceholderText(placeholder)
        self.edit.setInputMethodHints(Qt.ImhFormattedNumbersOnly)
        self.edit.setMinimumWidth(48)
        self.edit.installEventFilter(self)
        self.edit.textChanged.connect(self._on_text_changed)
        layout.addWidget(self.edit, 1)

        self.suffix_label = QLabel(suffix)
        self.suffix_label.setObjectName("fieldSuffix")
        self.suffix_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(self.suffix_label, 0)

        self._max_width = max_width
        self.setMinimumWidth(110 if large else 96)
        self.refresh_scale()

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 - совместимость с Qt
        """Подсвечивает всё поле, пока фокус находится во вводе."""
        if watched is self.edit and event.type() in (
            QEvent.Type.FocusIn,
            QEvent.Type.FocusOut,
        ):
            focused = event.type() == QEvent.Type.FocusIn
            if bool(self.property("focused")) != focused:
                self.setProperty("focused", focused)
                self.style().unpolish(self)
                self.style().polish(self)
                self.update()
        return super().eventFilter(watched, event)

    def refresh_scale(self) -> None:
        """Пересчитывает размеры поля под текущий масштаб интерфейса."""
        self._layout.setContentsMargins(0, 0, scaled(14 if self._large else 12), 0)
        self._layout.setSpacing(scaled(6))
        self.edit.setMinimumWidth(int(48 * max(0.8, current_scale())))
        if self._max_width:
            self.setMaximumWidth(scaled(self._max_width))
        else:
            self.setMaximumWidth(16777215)
        # Поле не должно сжиматься по высоте в тесном окне: иначе текст
        # обрезается, когда карточка упирается в край прокручиваемой области.
        self.setMinimumHeight(self.sizeHint().height())

    def _on_text_changed(self, text: str) -> None:
        value = parse_number(text)
        if abs(value - self._value) > 1e-12:
            self._value = value
            self.valueChanged.emit(value)

    def value(self) -> float:
        return parse_number(self.edit.text())

    def setValue(self, value: float) -> None:
        value = max(0.0, float(value or 0.0))
        text = _trim_number(value)
        if self.edit.text() == text and abs(value - self._value) < 1e-12:
            return
        self._value = value
        self.edit.blockSignals(True)
        self.edit.setText(text)
        self.edit.blockSignals(False)
        self.valueChanged.emit(value)

    def isEmpty(self) -> bool:
        return not self.edit.text().strip()

    def setSuffix(self, suffix: str) -> None:
        self._suffix = suffix
        self.suffix_label.setText(suffix)

    def suffix(self) -> str:
        return self._suffix

    def setPlaceholderText(self, text: str) -> None:
        self._placeholder = text
        self.edit.setPlaceholderText(text)

    def clear(self) -> None:
        self.edit.blockSignals(True)
        self.edit.clear()
        self.edit.blockSignals(False)
        if self._value != 0.0:
            self._value = 0.0
            self.valueChanged.emit(0.0)


def _trim_number(value: float) -> str:
    """Аккуратное представление числа без лишних нулей."""
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return f"{value:.2f}".rstrip("0").rstrip(".")


def fit_labels(widget: QWidget) -> None:
    """Задаёт подписям минимальную высоту по метрикам шрифта.

    Нужно после смены стилей или масштаба: Qt кэширует sizeHint подписи,
    и крупный или переносимый текст может обрезаться по высоте.
    """
    for label in widget.findChildren(QLabel):
        if not label.text().strip():
            continue
        height = label.fontMetrics().height()
        if label.wordWrap() and label.width() > 0:
            height = max(height, label.heightForWidth(label.width()))
        label.setMinimumHeight(height)


def label_block(label: str, hint: str = "") -> QVBoxLayout:
    """Вертикальный блок из подписи и пояснения."""
    block = QVBoxLayout()
    block.setSpacing(scaled(2))
    title = QLabel(label)
    title.setObjectName("fieldLabel")
    block.addWidget(title)
    if hint:
        hint_label = QLabel(hint)
        hint_label.setObjectName("hint")
        hint_label.setWordWrap(True)
        block.addWidget(hint_label)
    return block


class FieldRow(QWidget):
    """Строка настроек: подпись, пояснение и поле справа."""

    def __init__(
        self,
        label: str,
        field: QWidget,
        hint: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(scaled(16))
        layout.addLayout(label_block(label, hint), 1)

        self.field = field
        layout.addWidget(field, 0, Qt.AlignVCenter)

    def setEnabled(self, enabled: bool) -> None:  # noqa: N802 - совместимость с Qt
        super().setEnabled(enabled)
        self.field.setEnabled(enabled)

    def refresh_scale(self) -> None:
        """Пересчитывает отступы строки под текущий масштаб интерфейса."""
        self.layout().setSpacing(scaled(16))


class ToggleRow(QWidget):
    """Строка с текстом и переключателем справа."""

    def __init__(self, label: str, hint: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(scaled(16))
        layout.addLayout(label_block(label, hint), 1)

        self.switch = Switch()
        layout.addWidget(self.switch, 0, Qt.AlignVCenter)

    def refresh_scale(self) -> None:
        """Пересчитывает отступы строки под текущий масштаб интерфейса."""
        self.layout().setSpacing(scaled(16))


class Switch(QWidget):
    """Переключатель в стиле iOS с собственной отрисовкой."""

    toggled = Signal(bool)

    TRACK_W = 46
    TRACK_H = 26
    KNOB = 20
    ANIMATION_MS = 220

    def __init__(self, checked: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._checked = checked
        self._hover = False
        self._progress = 1.0 if checked else 0.0

        self._animation = QVariantAnimation(self)
        self._animation.setDuration(self.ANIMATION_MS)
        self._animation.setEasingCurve(QEasingCurve.InOutCubic)
        self._animation.valueChanged.connect(self._set_progress)

        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFixedSize(self.sizeHint())

    # -- состояние -------------------------------------------------------
    def isChecked(self) -> bool:  # noqa: N802 - совместимость с Qt
        return self._checked

    def setChecked(self, checked: bool, animate: bool = True) -> None:  # noqa: N802
        checked = bool(checked)
        if checked == self._checked:
            return
        self._checked = checked
        self._animate_to(1.0 if checked else 0.0, animate)
        self.toggled.emit(checked)

    def _animate_to(self, target: float, animate: bool) -> None:
        """Запускает анимацию бегунка или сразу ставит конечное положение."""
        self._animation.stop()
        if not animate or not self.isVisible():
            self._set_progress(target)
            return
        self._animation.setStartValue(self._progress)
        self._animation.setEndValue(target)
        self._animation.start()

    def _set_progress(self, value: float) -> None:
        self._progress = max(0.0, min(1.0, float(value)))
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        scale = current_scale()
        return QSize(round(self.TRACK_W * scale), round(self.TRACK_H * scale))

    def refresh_scale(self) -> None:
        """Применяет текущий масштаб интерфейса к размеру переключателя."""
        self.setFixedSize(self.sizeHint())
        self.update()

    # -- события ---------------------------------------------------------
    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.setChecked(not self._checked)
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            self.setChecked(not self._checked)
            return
        super().keyPressEvent(event)

    # -- отрисовка -------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802
        palette = current_palette()
        progress = max(0.0, min(1.0, self._progress))

        off_color = palette["text_faint"] if self._hover else palette["border_strong"]
        track = _blend_color(
            QColor(off_color),
            QColor(palette["accent"]),
            progress,
        )

        scale = current_scale()
        radius = self.height() / 2
        knob = max(10, round(self.KNOB * scale))
        margin = max(3, round(3 * scale))

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(0, 0, self.width(), self.height(), radius, radius)

        knob_color = _blend_color(QColor("#ffffff"), QColor(palette["surface"]), progress)
        knob_x = margin + round((self.width() - knob - 2 * margin) * progress)
        painter.setBrush(knob_color)
        painter.drawEllipse(knob_x, (self.height() - knob) // 2, knob, knob)

        if self.hasFocus():
            pen = QPen(QColor(palette["accent"]))
            pen.setWidth(2)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(1, 1, self.width() - 2, self.height() - 2, radius, radius)
        painter.end()


class SegmentedControl(QWidget):
    """Сегментированный переключатель (вклад-подобный)."""

    currentIndexChanged = Signal(int)

    def __init__(self, options: Sequence[str], current: int = 0, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("segmented")
        margin = scaled(3)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(margin, margin, margin, margin)
        layout.setSpacing(margin)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: list[QToolButton] = []
        self._index = 0

        for index, option in enumerate(options):
            button = QToolButton(self)
            button.setObjectName("segmentButton")
            button.setText(option)
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            button.clicked.connect(
                lambda checked=False, i=index: self._on_clicked(i, checked)
            )
            self._group.addButton(button, index)
            layout.addWidget(button)
            self._buttons.append(button)

        self._max_width = 0
        self.setCurrentIndex(current)

    def setMaxWidth(self, width: int) -> None:  # noqa: N802 - базовая ширина до масштаба
        self._max_width = int(width)
        self.refresh_scale()

    def refresh_scale(self) -> None:
        """Пересчитывает отступы и ширину под текущий масштаб интерфейса."""
        layout = self.layout()
        margin = scaled(3)
        if layout is not None:
            layout.setContentsMargins(margin, margin, margin, margin)
            layout.setSpacing(margin)
        if self._max_width:
            self.setMaximumWidth(scaled(self._max_width))
        else:
            self.setMaximumWidth(16777215)

    def _on_clicked(self, index: int, checked: bool) -> None:
        if checked and index != self._index:
            self._index = index
            self.currentIndexChanged.emit(index)

    def currentIndex(self) -> int:  # noqa: N802
        return self._index

    def setCurrentIndex(self, index: int, notify: bool = True) -> None:  # noqa: N802
        if not self._buttons:
            return
        index = max(0, min(int(index), len(self._buttons) - 1))
        changed = index != self._index
        self._index = index
        self._buttons[index].setChecked(True)
        if changed and notify:
            self.currentIndexChanged.emit(index)

    def setEnabled(self, enabled: bool) -> None:  # noqa: N802
        super().setEnabled(enabled)
        for button in self._buttons:
            button.setEnabled(enabled)


class SummaryRow(QWidget):
    """Строка «название — значение»."""

    def __init__(
        self,
        label: str,
        value: str = "0 ₽",
        highlight: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(scaled(12))

        self.label = QLabel(label)
        self.label.setObjectName(highlight or "summaryLabel")
        layout.addWidget(self.label, 1)

        self.value = QLabel(value)
        self.value.setObjectName(highlight or "summaryValue")
        self.value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(self.value, 0)

    def setValue(self, value: str) -> None:  # noqa: N802
        self.value.setText(value)

    def setValueColor(self, color: str) -> None:  # noqa: N802
        self.value.setStyleSheet(f"color: {color};")

    def refresh_scale(self) -> None:
        """Пересчитывает отступы строки под текущий масштаб интерфейса."""
        self.layout().setSpacing(scaled(12))


class MetricTile(QFrame):
    """Компактная метрика: подпись сверху, значение снизу."""

    def __init__(
        self,
        label: str,
        value: str = "—",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("metricTile")
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(scaled(12), scaled(10), scaled(12), scaled(10))
        self._layout.setSpacing(scaled(4))

        self.label = QLabel(label)
        self.label.setObjectName("metricLabel")
        self._layout.addWidget(self.label)

        self.value = QLabel(value)
        self.value.setObjectName("metricValue")
        self._layout.addWidget(self.value)

    def setValue(self, value: str) -> None:  # noqa: N802
        self.value.setText(value)

    def refresh_scale(self) -> None:
        """Пересчитывает отступы метрики под текущий масштаб интерфейса."""
        self._layout.setContentsMargins(scaled(12), scaled(10), scaled(12), scaled(10))
        self._layout.setSpacing(scaled(4))


class PriceBlock(QFrame):
    """Крупный блок с итоговой ценой."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("pricePanel")
        self.setProperty("empty", True)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(scaled(18), scaled(14), scaled(18), scaled(16))
        self._layout.setSpacing(scaled(2))

        self.label = QLabel("Цена для клиента")
        self.label.setObjectName("priceLabel")
        self._layout.addWidget(self.label)

        self.value = QLabel("—")
        self.value.setObjectName("priceValue")
        self.value.setProperty("empty", True)
        self._layout.addWidget(self.value)

        self.hint = QLabel("")
        self.hint.setObjectName("priceHint")
        self.hint.setWordWrap(True)
        self._layout.addWidget(self.hint)

    def setValue(self, value: str, hint: str = "", empty: bool = False) -> None:  # noqa: N802
        self.value.setText(value)
        self.hint.setText(hint)
        if bool(self.property("empty")) != empty:
            self.setProperty("empty", empty)
            self.value.setProperty("empty", empty)
            for widget in (self, self.value):
                widget.style().unpolish(widget)
                widget.style().polish(widget)
                widget.update()

    def refresh_scale(self) -> None:
        """Пересчитывает отступы блока под текущий масштаб интерфейса."""
        self._layout.setContentsMargins(scaled(18), scaled(14), scaled(18), scaled(16))
        self._layout.setSpacing(scaled(2))


class ButtonRow(QWidget):
    """Ряд кнопок (сохранение, сброс и т. п.)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.box = QHBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(scaled(10))

    def add(self, widget: QWidget) -> QWidget:
        self.box.addWidget(widget)
        return widget

    def add_stretch(self) -> None:
        self.box.addStretch(1)

    def refresh_scale(self) -> None:
        """Пересчитывает отступы ряда под текущий масштаб интерфейса."""
        self.box.setSpacing(scaled(10))


class ConfirmButton(QPushButton):
    """Кнопка с двухшаговым подтверждением опасного действия.

    Первый клик переводит кнопку в «заряженное» состояние и меняет текст
    на предупреждающий. Второй клик в течение ``timeout_ms`` испускает
    сигнал ``confirmed``. Если время вышло, кнопка потеряла фокус или
    пользователь кликнул мимо, состояние сбрасывается.
    """

    confirmed = Signal()

    def __init__(
        self,
        text: str,
        confirm_text: str = "Точно?",
        timeout_ms: int = 4000,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(text, parent)
        self._text = text
        self._confirm_text = confirm_text
        self._armed = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(timeout_ms)
        self._timer.timeout.connect(self.reset)
        self.clicked.connect(self._on_clicked)

    def isArmed(self) -> bool:  # noqa: N802 - совместимость с Qt
        """Возвращает True, если кнопка ждёт подтверждения."""
        return self._armed

    def reset(self) -> None:
        """Снимает «заряженное» состояние и возвращает исходный текст."""
        self._timer.stop()
        if not self._armed:
            return
        self._armed = False
        self.setText(self._text)
        self._set_danger(False)

    def _on_clicked(self) -> None:
        if not self._armed:
            self._armed = True
            self.setText(self._confirm_text)
            self._set_danger(True)
            self._timer.start()
            return
        self.reset()
        self.confirmed.emit()

    def _set_danger(self, value: bool) -> None:
        if self.property("danger") == value:
            return
        self.setProperty("danger", value)
        style = self.style()
        style.unpolish(self)
        style.polish(self)
        self.update()

    def focusOutEvent(self, event) -> None:  # noqa: N802 - совместимость с Qt
        self.reset()
        super().focusOutEvent(event)


__all__ = (
    "AmountField",
    "ButtonRow",
    "Card",
    "ConfirmButton",
    "Divider",
    "FieldRow",
    "label_block",
    "MetricTile",
    "PriceBlock",
    "SegmentedControl",
    "SummaryRow",
    "Switch",
    "ToggleRow",
)