"""Точка входа: создание QApplication, загрузка настроек и запуск окна."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from .db import SettingsStore, default_db_path
from .icons import load_app_icon
from .main_window import MainWindow
from .theme import build_qss, set_current_scale, set_current_theme

ORG_NAME = "CostOfPrint"
ORG_DOMAIN = "costofprint.local"
APP_NAME = "Cost of Print"
DESKTOP_FILE_NAME = "cost-of-print"


def run(argv: list[str] | None = None) -> int:
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setOrganizationDomain(ORG_DOMAIN)
    # Имя .desktop-файла: панель задач и док показывают иконку приложения,
    # а не значок python3 (совпадает с StartupWMClass в packaging/*.desktop)
    app.setDesktopFileName(DESKTOP_FILE_NAME)

    store = SettingsStore(default_db_path())
    settings = store.load_settings()

    set_current_theme(settings.theme)
    set_current_scale(settings.ui_scale)
    app.setStyleSheet(build_qss(settings.theme, settings.ui_scale))
    app.setWindowIcon(load_app_icon())

    window = MainWindow(app, store, settings)
    window.fit_to_screen(app.primaryScreen())
    window.show()

    try:
        return app.exec()
    finally:
        store.close()


if __name__ == "__main__":  # pragma: no cover
    sys.exit(run())