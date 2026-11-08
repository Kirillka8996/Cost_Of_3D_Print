"""Главное окно: боковая навигация, страницы, темы и адаптация под экран."""

from __future__ import annotations

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPropertyAnimation,
    QSize,
    QTimer,
    Qt,
)
from PySide6.QtGui import QFont, QFontDatabase, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .db import SettingsStore
from .icons import app_icon, nav_icon
from .models import THEME_DARK, THEME_LIGHT, Settings
from .pages.calc_page import CalcPage
from .pages.calculator_page import CalculatorPage
from .pages.settings_page import SettingsPage
from .responsive import (
    SIDEBAR_COMPACT_BELOW,
    SIDEBAR_COMPACT_MARGIN,
    SIDEBAR_COMPACT_WIDTH,
    SIDEBAR_FULL_WIDTH,
    SIDEBAR_MARGIN,
)
from .theme import (
    FONT_STACK,
    build_qss,
    clamp_scale,
    current_palette,
    current_scale,
    current_theme,
    set_current_scale,
    set_current_theme,
)
from .widgets import Divider, Switch, fit_labels, scaled

PAGE_IDS = ("calc", "settings", "calculator")
PAGE_LABELS = (
    ("calc", "Расчёт"),
    ("settings", "Настройки"),
    ("calculator", "Калькулятор"),
)
BASE_FONT_POINT_SIZE = 10.0
MIN_WINDOW_WIDTH = 860
MIN_WINDOW_HEIGHT = 560
THEME_ANIMATION_MS = 480


class MainWindow(QMainWindow):
    def __init__(
        self,
        app: QApplication,
        store: SettingsStore,
        settings: Settings,
    ) -> None:
        super().__init__()
        self._app = app
        self._store = store
        self._settings = settings
        self._compact_sidebar: bool | None = None
        self._theme_overlay: QLabel | None = None
        self._theme_animation: QPropertyAnimation | None = None

        self.setWindowTitle("Cost of Print — себестоимость 3D-печати")
        self.setMinimumSize(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)
        self.resize(1280, 840)

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)

        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_sidebar())

        self.stack = QStackedWidget()
        self.calc_page = CalcPage(store, settings)
        self.settings_page = SettingsPage(store, settings)
        self.calculator_page = CalculatorPage(store)
        self.stack.addWidget(self.calc_page)
        self.stack.addWidget(self.settings_page)
        self.stack.addWidget(self.calculator_page)
        layout.addWidget(self.stack, 1)

        self.settings_page.settingsChanged.connect(self._on_settings_changed)
        self.settings_page.themeToggled.connect(self.apply_theme)
        self.settings_page.scaleToggled.connect(self.apply_scale)

        self._apply_theme(settings.theme, persist=False)
        self._apply_scale(settings.ui_scale, persist=False)
        self.select_page("calc")
        # Рамка фокуса нужна для клавиатуры, но при запуске она выглядит
        # как случайная обводка на активном пункте меню.
        self.nav_buttons["calc"].clearFocus()

    # -- боковая навигация ------------------------------------------------
    def _build_sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        self._sidebar = sidebar

        layout = QVBoxLayout(sidebar)
        margin = scaled(SIDEBAR_MARGIN)
        layout.setContentsMargins(margin, scaled(24), margin, scaled(20))
        layout.setSpacing(scaled(6))

        self.brand_box = QWidget()
        self.brand_box.setObjectName("sidebarBrand")
        brand_layout = QHBoxLayout(self.brand_box)
        brand_layout.setContentsMargins(0, 0, 0, 0)
        brand_layout.setSpacing(scaled(10))

        self.logo_label = QLabel()
        self.logo_label.setObjectName("sidebarLogo")
        brand_layout.addWidget(self.logo_label, 0, Qt.AlignVCenter)

        self.brand_text = QWidget()
        brand_text_layout = QVBoxLayout(self.brand_text)
        brand_text_layout.setContentsMargins(0, 0, 0, 0)
        brand_text_layout.setSpacing(scaled(1))

        self.title_label = QLabel("Cost of Print")
        self.title_label.setObjectName("sidebarTitle")
        brand_text_layout.addWidget(self.title_label)

        self.subtitle_label = QLabel("учёт себестоимости 3D-печати")
        self.subtitle_label.setObjectName("sidebarSubtitle")
        self.subtitle_label.setWordWrap(True)
        brand_text_layout.addWidget(self.subtitle_label)

        brand_layout.addWidget(self.brand_text, 1)
        layout.addWidget(self.brand_box)
        layout.addSpacing(scaled(18))

        self.section_label = QLabel("РАЗДЕЛЫ")
        self.section_label.setObjectName("sidebarSection")
        layout.addWidget(self.section_label)
        layout.addSpacing(scaled(6))

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: dict[str, QToolButton] = {}

        for page_id, label in PAGE_LABELS:
            button = QToolButton()
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.setToolTip(label)
            button.setText(label)
            button.setMinimumHeight(scaled(42))
            button.setIconSize(self._icon_size())
            button.clicked.connect(
                lambda _checked=False, target=page_id: self.select_page(target)
            )
            button.toggled.connect(lambda _checked=False: self._refresh_nav_icons())
            self.nav_group.addButton(button)
            self.nav_buttons[page_id] = button
            layout.addWidget(button)

        layout.addStretch(1)
        layout.addWidget(Divider())

        self.theme_box = QWidget()
        self.theme_layout = QHBoxLayout(self.theme_box)
        self.theme_layout.setContentsMargins(0, 0, 0, 0)
        self.theme_layout.setSpacing(scaled(10))
        self.theme_label = QLabel("Тёмная тема")
        self.theme_label.setObjectName("switchText")
        self.theme_switch = Switch(self._settings.theme == THEME_DARK)
        self.theme_switch.setToolTip("Тёмная или светлая тема")
        self.theme_switch.toggled.connect(self._on_theme_switch)
        layout.addWidget(self.theme_box)

        self.version_label = QLabel(f"v{__version__}")
        self.version_label.setObjectName("sidebarSubtitle")
        layout.addSpacing(scaled(4))
        layout.addWidget(self.version_label)

        self._refresh_nav_icons()
        self._update_sidebar_mode()
        return sidebar

    @staticmethod
    def _icon_size() -> QSize:
        size = round(20 * current_scale())
        return QSize(size, size)

    def select_page(self, page_id: str) -> None:
        if page_id not in PAGE_IDS:
            page_id = PAGE_IDS[0]
        self.stack.setCurrentIndex(PAGE_IDS.index(page_id))
        self.nav_buttons[page_id].setChecked(True)

    # -- адаптация под экран ---------------------------------------------
    def _active_screen(self):
        """Экран, на котором находится окно (или основной)."""
        return self.screen() or self._app.primaryScreen()

    def center_on_screen(self, screen=None) -> None:
        """Ставит окно по центру экрана."""
        screen = screen or self._active_screen()
        if screen is None:
            return
        available = screen.availableGeometry()
        frame = self.frameGeometry()
        x = available.x() + (available.width() - frame.width()) // 2
        y = available.y() + (available.height() - frame.height()) // 2
        if self.x() != x or self.y() != y:
            self.move(x, y)

    def keep_on_screen(self) -> None:
        """Возвращает окно в видимую область экрана, если оно вылезло за края."""
        screen = self._active_screen()
        if screen is None:
            return
        available = screen.availableGeometry()
        frame = self.frameGeometry()
        x = min(max(frame.x(), available.left()), max(available.left(), available.right() - frame.width()))
        y = min(max(frame.y(), available.top()), max(available.top(), available.bottom() - frame.height()))
        if (x, y) != (frame.x(), frame.y()):
            self.move(x, y)

    def position_on_screen(self) -> None:
        """Центрирует окно, если оно помещается, иначе возвращает в экран."""
        screen = self._active_screen()
        if screen is None:
            return
        available = screen.availableGeometry()
        frame = self.frameGeometry()
        fits = frame.width() <= available.width() and frame.height() <= available.height()
        if fits:
            self.center_on_screen(screen)
        else:
            self.keep_on_screen()

    def resizeEvent(self, event) -> None:  # noqa: N802 - совместимость с Qt
        super().resizeEvent(event)
        self._update_sidebar_mode()
        # Скрытые вкладки не получают resize-события через стек, поэтому
        # ширину контент-колонок синхронизируем здесь явно.
        self._refresh_scales()
        self._sync_theme_overlay_geometry()
        self.position_on_screen()

    def moveEvent(self, event) -> None:  # noqa: N802 - совместимость с Qt
        super().moveEvent(event)
        self.keep_on_screen()

    def changeEvent(self, event) -> None:  # noqa: N802 - совместимость с Qt
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            QTimer.singleShot(0, self.position_on_screen)

    def fit_to_screen(self, screen) -> None:
        """Подгоняет размер и положение окна под доступную область экрана."""
        if screen is None:
            return
        available = screen.availableGeometry()
        width = min(1280, int(available.width() * 0.92))
        height = min(840, int(available.height() * 0.92))
        self.setMinimumSize(
            min(MIN_WINDOW_WIDTH, max(640, available.width() - 40)),
            min(MIN_WINDOW_HEIGHT, max(480, available.height() - 60)),
        )
        self.resize(max(width, self.minimumWidth()), max(height, self.minimumHeight()))
        self.center_on_screen(screen)

    # -- настройки, темы и масштаб ---------------------------------------
    def _on_settings_changed(self, settings: Settings) -> None:
        self._settings = settings
        self.calc_page.apply_settings(settings)

    def _on_theme_switch(self, checked: bool) -> None:
        self.apply_theme(THEME_DARK if checked else THEME_LIGHT)

    def apply_theme(self, theme: str) -> None:
        self._apply_theme(theme, persist=True)

    def _restyle(self) -> None:
        """Переприменяет стили: Qt кэширует размеры под старый QSS."""
        self._app.setStyleSheet(build_qss(self._settings.theme, self._settings.ui_scale))
        for widget in [self, *self.findChildren(QWidget)]:
            style = widget.style()
            style.unpolish(widget)
            style.polish(widget)
            widget.updateGeometry()
            layout = widget.layout()
            if layout is not None:
                layout.invalidate()
        fit_labels(self)
        QTimer.singleShot(0, lambda: fit_labels(self))

    def _apply_theme(self, theme: str, persist: bool) -> None:
        theme = theme if theme in (THEME_DARK, THEME_LIGHT) else THEME_DARK
        old_theme = current_theme()
        animate = persist and self.isVisible() and theme != old_theme

        # Снимок старой темы нужен для плавного затухания поверх нового вида.
        self._clear_theme_overlay()
        old_pixmap = self.grab() if animate else None

        set_current_theme(theme)
        self._settings = Settings(**{**self._settings.as_dict(), "theme": theme})

        wants_dark = theme == THEME_DARK
        if self.theme_switch.isChecked() != wants_dark:
            previous = self.theme_switch.blockSignals(True)
            self.theme_switch.setChecked(wants_dark, animate=True)
            self.theme_switch.blockSignals(previous)

        self._restyle()
        self._refresh_scales()
        self._refresh_nav_icons()
        self._update_sidebar_mode(force=True)

        if persist:
            self._store.save_settings(self._settings)
        self.settings_page.set_settings(self._settings)

        for page in (self.calc_page, self.settings_page, self.calculator_page):
            page.update()

        if old_pixmap is not None and not old_pixmap.isNull():
            self._show_theme_overlay(old_pixmap)

    def _show_theme_overlay(self, pixmap: QPixmap) -> None:
        """Плавно растворяет снимок прежней темы поверх нового интерфейса."""
        overlay = QLabel(self)
        overlay.setObjectName("themeOverlay")
        overlay.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        overlay.setAttribute(Qt.WA_NoSystemBackground, True)
        overlay.setScaledContents(True)
        overlay.setPixmap(pixmap)
        overlay.setGeometry(self.rect())

        effect = QGraphicsOpacityEffect(overlay)
        effect.setOpacity(1.0)
        overlay.setGraphicsEffect(effect)
        overlay.show()
        overlay.raise_()

        animation = QPropertyAnimation(effect, b"opacity", self)
        animation.setDuration(THEME_ANIMATION_MS)
        animation.setStartValue(1.0)
        animation.setEndValue(0.0)
        animation.setEasingCurve(QEasingCurve.InOutSine)
        animation.finished.connect(self._clear_theme_overlay)

        self._theme_overlay = overlay
        self._theme_animation = animation
        animation.start()

    def _clear_theme_overlay(self) -> None:
        """Убирает снимок и анимацию предыдущего переключения темы."""
        animation = self._theme_animation
        self._theme_animation = None
        if animation is not None:
            animation.stop()
            animation.deleteLater()

        overlay = self._theme_overlay
        self._theme_overlay = None
        if overlay is not None:
            overlay.hide()
            overlay.setParent(None)
            overlay.deleteLater()

    def _sync_theme_overlay_geometry(self) -> None:
        overlay = getattr(self, "_theme_overlay", None)
        if overlay is not None:
            overlay.setGeometry(self.rect())

    def apply_scale(self, scale: float) -> None:
        self._apply_scale(scale, persist=True)

    def _apply_scale(self, scale: float, persist: bool) -> None:
        scale = clamp_scale(scale)
        set_current_scale(scale)
        self._settings = Settings(**{**self._settings.as_dict(), "ui_scale": scale})

        font = QFont(self.pick_font_family())
        font.setPointSizeF(BASE_FONT_POINT_SIZE * scale)
        self._app.setFont(font)
        self._restyle()
        self._refresh_scales()
        self._update_sidebar_mode(force=True)
        self._refresh_nav_icons()

        if persist:
            self._store.save_settings(self._settings)
        self.settings_page.set_settings(self._settings)

    def _refresh_scales(self) -> None:
        """Обновляет размеры всех виджетов, зависящих от масштаба."""
        for widget in self.findChildren(QWidget):
            refresh = getattr(widget, "refresh_scale", None)
            if callable(refresh):
                refresh()
        sidebar_layout = self._sidebar.layout()
        if sidebar_layout is not None:
            sidebar_layout.setSpacing(scaled(6))
        self.brand_box.layout().setSpacing(scaled(10))
        self.brand_text.layout().setSpacing(scaled(1))
        self.theme_layout.setSpacing(scaled(10))
        for page in (self.calc_page, self.settings_page, self.calculator_page):
            page.refresh_scale()
            sync_content_width = getattr(page, "sync_content_width", None)
            if callable(sync_content_width):
                sync_content_width(self.width() - self._sidebar.width())
        fit_labels(self)

    def _update_sidebar_mode(self, force: bool = False) -> None:
        compact = self.width() < SIDEBAR_COMPACT_BELOW
        if not force and compact == self._compact_sidebar:
            return
        self._compact_sidebar = compact

        margin = scaled(SIDEBAR_COMPACT_MARGIN if compact else SIDEBAR_MARGIN)
        self._sidebar.setFixedWidth(self._sidebar_width(compact))
        self._sidebar.layout().setContentsMargins(
            margin, scaled(24), margin, scaled(20)
        )
        for widget in (self.brand_text, self.section_label, self.version_label):
            widget.setVisible(not compact)
        self.theme_label.setVisible(not compact)
        self.brand_box.layout().setSpacing(scaled(10))
        self.brand_box.layout().setAlignment(
            self.logo_label,
            Qt.AlignHCenter if compact else Qt.AlignLeft | Qt.AlignVCenter,
        )
        self._refresh_logo()

        for page_id, button in self.nav_buttons.items():
            label = dict(PAGE_LABELS)[page_id]
            button.setText("" if compact else label)
            button.setToolButtonStyle(
                Qt.ToolButtonStyle.ToolButtonIconOnly
                if compact
                else Qt.ToolButtonStyle.ToolButtonTextBesideIcon
            )
            button.setToolTip(label)
            button.setMinimumHeight(scaled(42))
            if compact:
                button.setMinimumWidth(self._icon_size().width())

        self._layout_theme_row(compact)
        self._refresh_nav_icons()

    def _sidebar_width(self, compact: bool) -> int:
        """Ширина сайдбара: в компактном виде он вмещает переключатель темы."""
        if not compact:
            return scaled(SIDEBAR_FULL_WIDTH)
        margins = 2 * scaled(SIDEBAR_COMPACT_MARGIN)
        return max(scaled(SIDEBAR_COMPACT_WIDTH), self.theme_switch.sizeHint().width() + margins + scaled(6))

    def _layout_theme_row(self, compact: bool) -> None:
        """В компактном виде переключатель темы центрируется без подписи."""
        layout = self.theme_layout
        while layout.count():
            layout.takeAt(0)
        if compact:
            layout.addStretch(1)
            layout.addWidget(self.theme_switch)
            layout.addStretch(1)
        else:
            layout.addWidget(self.theme_label)
            layout.addStretch(1)
            layout.addWidget(self.theme_switch)
        layout.setSpacing(scaled(10))
        layout.activate()

    def _refresh_nav_icons(self) -> None:
        palette = current_palette()
        for page_id, button in self.nav_buttons.items():
            color = palette["accent"] if button.isChecked() else palette["text_muted"]
            button.setIcon(nav_icon(page_id, color))
            button.setIconSize(self._icon_size())

    def _refresh_logo(self) -> None:
        """Перерисовывает логотип сайдбара под текущий масштаб и режим."""
        size = scaled(30 if self._compact_sidebar else 32)
        self.logo_label.setFixedSize(size, size)
        self.logo_label.setPixmap(app_icon(size=size).pixmap(size, size))

    # -- шрифт -----------------------------------------------------------
    @staticmethod
    def pick_font_family() -> str:
        """Выбирает первый доступный шрифт из списка предпочтений."""
        available = set(QFontDatabase.families())
        for family in FONT_STACK:
            if family in available:
                return family
        return QFont().family()

    def closeEvent(self, event) -> None:  # noqa: N802
        self._clear_theme_overlay()
        self._store.save_settings(self._settings)
        self._store.close()
        super().closeEvent(event)