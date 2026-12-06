"""Вкладка «Калькулятор»: выражения, проценты и история расчётов."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtWidgets import (
    QApplication,
    QGridLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..calculator import evaluate_expression
from ..db import SettingsStore
from ..responsive import ContentColumn, ResponsiveGrid
from ..widgets import Card, ConfirmButton, scaled

STATE_KEY = "calculator"
HISTORY_LIMIT = 50

# (подпись, строка, колонка, число колонок, роль)
_BUTTONS: tuple[tuple[str, int, int, int, str], ...] = (
    ("C", 0, 0, 1, "clear"),
    ("←", 0, 1, 1, "clear"),
    ("(", 0, 2, 1, "operator"),
    (")", 0, 3, 1, "operator"),
    ("7", 1, 0, 1, "digit"),
    ("8", 1, 1, 1, "digit"),
    ("9", 1, 2, 1, "digit"),
    ("÷", 1, 3, 1, "operator"),
    ("4", 2, 0, 1, "digit"),
    ("5", 2, 1, 1, "digit"),
    ("6", 2, 2, 1, "digit"),
    ("×", 2, 3, 1, "operator"),
    ("1", 3, 0, 1, "digit"),
    ("2", 3, 1, 1, "digit"),
    ("3", 3, 2, 1, "digit"),
    ("−", 3, 3, 1, "operator"),
    ("0", 4, 0, 1, "digit"),
    (".", 4, 1, 1, "digit"),
    ("%", 4, 2, 1, "operator"),
    ("+", 4, 3, 1, "operator"),
    ("±", 5, 0, 1, "operator"),
    ("=", 5, 1, 3, "equals"),
)


def _format_result(value: float) -> str:
    """Аккуратно показывает результат без хвоста из нулей и «-0»."""
    if abs(value) < 1e-12:
        value = 0.0
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    return f"{value:.10f}".rstrip("0").rstrip(".") or "0"


class CalculatorPage(QWidget):
    """Калькулятор: + − × ÷, скобки, проценты, история и живой результат.

    Выражение можно набирать мышью по кнопкам, с клавиатуры или править
    прямо в строке ввода. Под строкой показывается предварительный результат,
    а готовые вычисления складываются в историю: нажатие на запись подставляет
    её результат в выражение.
    """

    def __init__(
        self,
        store: SettingsStore | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._store = store
        self._expr = "0"
        self._updating = False
        self._just_evaluated = False
        self._loading_history = False
        self._history_entries: list[dict[str, str]] = []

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

        title = QLabel("Калькулятор")
        title.setObjectName("pageTitle")
        column.add(title)

        subtitle = QLabel(
            "Быстрые вычисления: скобки, проценты, живой результат и история расчётов."
        )
        subtitle.setObjectName("pageSubtitle")
        subtitle.setWordWrap(True)
        column.add(subtitle)

        self.grid = ResponsiveGrid(two_columns_above=820)
        self.grid.add_card(self._build_calculator_card(), column=0)
        self.grid.add_card(self._build_history_card(), column=1)
        column.add(self.grid)

        self._load_history()

    # -- построение ------------------------------------------------------
    def _build_calculator_card(self) -> Card:
        self.copy_button = QPushButton("Копировать")
        self.copy_button.setObjectName("linkButton")
        self.copy_button.setCursor(Qt.PointingHandCursor)
        self.copy_button.setToolTip("Скопировать результат в буфер обмена")
        self.copy_button.clicked.connect(self._copy_result)

        card = Card(
            "Выражение",
            "Можно вводить с клавиатуры: Enter — посчитать, Esc — очистить.",
            action=self.copy_button,
        )

        self.display = QLineEdit("0")
        self.display.setObjectName("calcDisplay")
        self.display.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.display.setPlaceholderText("0")
        self.display.textChanged.connect(self._on_display_changed)
        self.display.installEventFilter(self)
        card.add(self.display)

        self.preview_label = QLabel("")
        self.preview_label.setObjectName("calcPreview")
        self.preview_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.preview_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        card.add(self.preview_label)

        grid = QGridLayout()
        self._buttons_grid = grid
        grid.setContentsMargins(0, scaled(4), 0, 0)
        grid.setHorizontalSpacing(scaled(8))
        grid.setVerticalSpacing(scaled(8))

        self._buttons: dict[str, QPushButton] = {}
        for text, row, column, span, kind in _BUTTONS:
            button = QPushButton(text)
            button.setObjectName("calcButton")
            button.setProperty("kind", kind)
            button.setCursor(Qt.PointingHandCursor)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            button.setMinimumHeight(scaled(46))
            button.clicked.connect(
                lambda checked=False, value=text: self._on_button(value)
            )
            grid.addWidget(button, row, column, 1, span)
            self._buttons[text] = button

        for column_index in range(4):
            grid.setColumnStretch(column_index, 1)
        card.add_layout(grid)

        self.result_label = QLabel("")
        self.result_label.setObjectName("cardHint")
        self.result_label.setWordWrap(True)
        card.add(self.result_label)
        return card

    def _build_history_card(self) -> Card:
        self.clear_history_button = ConfirmButton("Очистить")
        self.clear_history_button.setObjectName("linkButton")
        self.clear_history_button.setCursor(Qt.PointingHandCursor)
        self.clear_history_button.confirmed.connect(self._clear_history)

        card = Card(
            "История",
            "Здесь сохраняются последние вычисления. Нажмите на запись, "
            "чтобы подставить её результат.",
            action=self.clear_history_button,
        )
        self.history_card = card

        # Список всегда видим и всегда занимает свою минимальную высоту:
        # иначе карточка не успевает пересчитать размер при появлении
        # первой записи и строки обрезаются.
        self.history_list = QListWidget()
        self.history_list.setObjectName("calcHistory")
        self.history_list.setFocusPolicy(Qt.NoFocus)
        self.history_list.setWordWrap(True)
        self.history_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.history_list.setMinimumHeight(scaled(220))
        self.history_list.itemClicked.connect(self._on_history_clicked)
        card.add(self.history_list, 1)
        return card

    # -- адаптация под ширину и масштаб ----------------------------------
    def sync_content_width(self, window_width: int) -> None:
        """Пересчитывает ширину контент-колонки по ширине окна."""
        margins = self._page_layout.contentsMargins()
        self._column.set_available_width(window_width - margins.left() - margins.right())

    def resizeEvent(self, event) -> None:  # noqa: N802 - совместимость с Qt
        super().resizeEvent(event)
        self.sync_content_width(self.width())

    def refresh_scale(self) -> None:
        """Пересчитывает отступы и размеры под текущий масштаб интерфейса."""
        self._page_layout.setContentsMargins(
            scaled(30), scaled(26), scaled(30), scaled(30)
        )
        self._page_layout.setSpacing(scaled(16))
        self._buttons_grid.setContentsMargins(0, scaled(4), 0, 0)
        self._buttons_grid.setHorizontalSpacing(scaled(8))
        self._buttons_grid.setVerticalSpacing(scaled(8))
        for button in self._buttons.values():
            button.setMinimumHeight(scaled(46))
        self.display.setMinimumHeight(scaled(64))
        self.preview_label.setMinimumHeight(self.preview_label.fontMetrics().height())
        self.history_list.setMinimumHeight(scaled(220))
        self.sync_content_width(self.width())

    def showEvent(self, event) -> None:  # noqa: N802 - совместимость с Qt
        super().showEvent(event)
        # При переходе на вкладку удобно сразу печатать, не кликая по строке.
        QTimer.singleShot(0, self.display.setFocus)

    # -- клавиатура ------------------------------------------------------
    def eventFilter(self, obj, event):  # noqa: N802 - совместимость с Qt
        if obj is self.display and event.type() == QEvent.Type.KeyPress:
            return self._handle_key(event)
        return super().eventFilter(obj, event)

    def _handle_key(self, event) -> bool:
        key = event.key()
        text = event.text()

        if key in (Qt.Key_Return, Qt.Key_Enter):
            self._apply_expression()
            return True
        if key == Qt.Key_Escape:
            self._on_button("C")
            return True
        if key in (Qt.Key_Backspace, Qt.Key_Delete):
            # Обычная правка строки: Backspace/Delete работают у курсора.
            return False
        if text == "=":
            self._apply_expression()
            return True

        if text and text in "0123456789.,+-*/xXхХ()%":
            char = text
            if char == ",":
                char = "."
            elif char in "xXхХ*":
                char = "×"
            elif char == "/":
                char = "÷"
            elif char == "-":
                char = "−"
            self._insert(char)
            return True
        return False

    def _insert(self, char: str) -> None:
        """Вставляет символ в позицию курсора, заменяя выделение."""
        text = self.display.text()
        selected = self.display.hasSelectedText()
        if selected:
            start = self.display.selectionStart()
            end = self.display.selectionEnd()
        else:
            start = end = self.display.cursorPosition()

        if not selected and text == "0" and start == 1:
            if char == ".":
                self._set_text("0.", cursor=2)
                return
            if char not in "+−×÷%)":
                text = ""
                start = end = 0

        if self._just_evaluated:
            # После «=» цифра или «(» начинают новое выражение,
            # а оператор продолжает работу с результатом.
            if char == ")":
                return
            if char not in "+−×÷%":
                text = ""
                start = end = 0
            self._just_evaluated = False

        new_text = text[:start] + char + text[end:]
        self._set_text(new_text, cursor=start + len(char))

    # -- кнопки ----------------------------------------------------------
    def _on_button(self, value: str) -> None:
        if value == "←":
            self._backspace()
            return
        if value == "C":
            self._set_text("0")
            self._just_evaluated = False
            return
        if value == "=":
            self._apply_expression()
            return
        if value == "±":
            self._negate()
            return
        if value in ("+", "−", "×", "÷", "%", "(", ")"):
            self._append_operator(value)
            return
        self._append_number(value)

    def _backspace(self) -> None:
        """Удаляет символ перед курсором (а не всегда последний)."""
        self._just_evaluated = False
        text = self.display.text()
        if not text:
            self._set_text("0")
            return
        position = self.display.cursorPosition()
        if position <= 0:
            return
        new_text = text[: position - 1] + text[position:]
        if new_text:
            self._set_text(new_text, cursor=position - 1)
        else:
            self._set_text("0")

    def _append_number(self, digit: str) -> None:
        if self._just_evaluated:
            self._just_evaluated = False
            self._set_text("0." if digit == "." else digit)
            return

        current = self.display.text()
        if current in ("", "0", "Ошибка"):
            self._set_text("0." if digit == "." else digit)
            return

        if digit == ".":
            if "." in self._last_number(current):
                return
            self._set_text(current + ".")
            return

        self._set_text(current + digit)

    @staticmethod
    def _last_number(text: str) -> str:
        """Возвращает число в конце выражения (для проверки второй точки)."""
        index = len(text)
        while index > 0 and (text[index - 1].isdigit() or text[index - 1] == "."):
            index -= 1
        return text[index:]

    def _append_operator(self, operator: str) -> None:
        """Добавляет оператор, скобку или процент в текущее выражение."""
        current = self.display.text()
        if current == "Ошибка":
            current = "0"
        just_evaluated = self._just_evaluated
        self._just_evaluated = False
        last = current[-1] if current else ""

        if operator in ("+", "−", "×", "÷"):
            if last in ("+", "−", "×", "÷"):
                # Заменяем последний оператор, а не копим «2+×».
                self._set_text(current[:-1] + operator)
                return
            if not current or last in ("(", "%"):
                return
            self._set_text(current + operator)
            return

        if operator == "%":
            if last.isdigit() or last in (".", ")"):
                self._set_text(current + operator)
            return

        if operator == "(":
            if last == "(":
                return
            if just_evaluated or current in ("", "0"):
                self._set_text("(")
            else:
                self._set_text(current + operator)
            return

        # Закрывающая скобка ставится только если есть что закрывать.
        opens = current.count("(")
        closes = current.count(")")
        if opens <= closes:
            return
        if not (last.isdigit() or last in (".", "%", ")")):
            return
        self._set_text(current + operator)

    def _negate(self) -> None:
        """Меняет знак последнего числа в выражении."""
        current = self.display.text()
        if current in ("", "0", "Ошибка"):
            return
        self._just_evaluated = False

        index = len(current)
        while index > 0 and (current[index - 1].isdigit() or current[index - 1] == "."):
            index -= 1
        if index == len(current):
            return

        if index > 0 and current[index - 1] in ("−", "-"):
            before = current[index - 2] if index >= 2 else ""
            if before and (before.isdigit() or before in ")%"):
                # Перед числом стоит бинарный минус: «2−3» → «2−−3».
                self._set_text(current[:index] + "−" + current[index:])
            else:
                # Минус унарный: «2+−3» → «2+3», «−5» → «5».
                self._set_text(current[: index - 1] + current[index:])
        else:
            self._set_text(current[:index] + "−" + current[index:])

    # -- вычисление ------------------------------------------------------
    def _apply_expression(self) -> None:
        expression = self.display.text().strip()
        if not expression:
            self._set_text("0")
            self._just_evaluated = False
            return

        try:
            result = evaluate_expression(expression)
        except Exception:
            self._set_text("Ошибка")
            self.result_label.setText("Проверьте выражение: скобки и операторы.")
            self._just_evaluated = False
            return

        text = _format_result(result)
        self._set_text(text)
        self.preview_label.setText("")
        self.result_label.setText(f"Результат: {text}")
        self._just_evaluated = True
        self._add_history(expression, text)

    def _set_text(self, text: str, cursor: int | None = None) -> None:
        """Устанавливает текст в строке и синхронизирует внутреннее выражение."""
        self._updating = True
        try:
            self.display.setText(text if text else "0")
            position = len(self.display.text()) if cursor is None else cursor
            self.display.setCursorPosition(
                max(0, min(position, len(self.display.text())))
            )
        finally:
            self._updating = False
        self._expr = self.display.text()
        self.result_label.setText("")
        self._update_preview()

    def _on_display_changed(self, text: str) -> None:
        """Вызывается при изменении текста в строке (в т.ч. с клавиатуры)."""
        if self._updating:
            return
        self._expr = text if text else "0"
        self._just_evaluated = False
        self.result_label.setText("")
        self._update_preview()

    def _update_preview(self) -> None:
        """Показывает «= результат», пока выражение ещё не посчитано."""
        text = self.display.text().strip()
        if not text or text in ("0", "Ошибка"):
            self.preview_label.setText("")
            return
        if not any(char in text for char in "+−×÷*/%()"):
            self.preview_label.setText("")
            return
        try:
            result = evaluate_expression(text)
        except Exception:
            self.preview_label.setText("")
            return
        self.preview_label.setText(f"= {_format_result(result)}")

    def _copy_result(self) -> None:
        """Копирует текущее значение из строки в буфер обмена."""
        text = self.display.text().strip()
        if not text or text == "Ошибка":
            return
        QApplication.clipboard().setText(text)
        self.copy_button.setText("Скопировано")
        QTimer.singleShot(1200, lambda: self.copy_button.setText("Копировать"))

    # -- история ---------------------------------------------------------
    def _add_history(self, expression: str, result: str) -> None:
        entry = {"expr": expression, "result": result}
        if self._history_entries and self._history_entries[0] == entry:
            return
        self._history_entries.insert(0, entry)
        del self._history_entries[HISTORY_LIMIT:]
        self.clear_history_button.reset()
        self._rebuild_history()
        self._save_history()

    def _on_history_clicked(self, item: QListWidgetItem) -> None:
        result = item.data(Qt.UserRole + 1)
        if not result:
            return
        self._set_text(str(result))
        self._just_evaluated = True
        self.display.setFocus()

    def _clear_history(self) -> None:
        self._history_entries.clear()
        self._rebuild_history()
        self._save_history()

    def _rebuild_history(self) -> None:
        self.history_list.clear()
        for entry in self._history_entries:
            item = QListWidgetItem(f"{entry['expr']} = {entry['result']}")
            item.setData(Qt.UserRole, entry["expr"])
            item.setData(Qt.UserRole + 1, entry["result"])
            item.setToolTip("Нажмите, чтобы подставить результат")
            self.history_list.addItem(item)

        has_entries = bool(self._history_entries)
        if not has_entries:
            self.clear_history_button.reset()
        self.clear_history_button.setEnabled(has_entries)
        if not has_entries:
            # Заполнитель занимает место в списке, поэтому карточка
            # не меняет высоту при появлении первой записи.
            placeholder = QListWidgetItem("Пока пусто. Посчитайте выражение.")
            placeholder.setFlags(Qt.NoItemFlags)
            placeholder.setTextAlignment(Qt.AlignCenter)
            self.history_list.addItem(placeholder)

        self.history_list.updateGeometry()
        self.history_card.updateGeometry()
        layout = self.history_card.layout()
        if layout is not None:
            layout.activate()

    def _load_history(self) -> None:
        self._loading_history = True
        entries: list[dict[str, str]] = []
        if self._store is not None:
            state = self._store.load_state().get(STATE_KEY, {})
            raw = state.get("history", []) if isinstance(state, dict) else []
            if isinstance(raw, list):
                for item in raw:
                    if not isinstance(item, dict):
                        continue
                    expression = item.get("expr")
                    result = item.get("result")
                    if expression and result:
                        entries.append(
                            {"expr": str(expression), "result": str(result)}
                        )
        self._history_entries = entries[:HISTORY_LIMIT]
        self._rebuild_history()
        self._loading_history = False

    def _save_history(self) -> None:
        if self._store is None or self._loading_history:
            return
        self._store.save_state({STATE_KEY: {"history": self._history_entries}})
