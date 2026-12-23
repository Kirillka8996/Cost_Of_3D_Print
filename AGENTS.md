# AGENTS.md

Настольное приложение PySide6 для расчёта себестоимости и цены 3D-печатных деталей.
Приложение запускается прямо из исходников; сборка через PyInstaller опциональна
(`requirements-dev.txt`), а обычная работа требует только `PySide6` (`requirements.txt`).

## Команды

```bash
python3 main.py                                        # запуск (main.py сам добавляет корень в sys.path)
python3 -m unittest discover -s tests                  # все 144 теста, ~14 с, headless
python3 -m unittest tests.test_calculator              # один модуль: 43/10/24/54/9/4 (calc/db/export/gui/installer/packaging)
python3 -m unittest tests.test_export                  # экспорт: CSV и PDF
python3 -m unittest tests.test_db.SomeTests.test_name  # один тест
python3 tools/build.py                                 # onedir-сборка (PyInstaller)
python3 tools/build.py --onefile                       # один исполняемый файл
python3 tools/build.py --appimage                      # AppImage (нужен appimagetool)
```

- `tests/test_gui_smoke.py` сам выставляет `QT_QPA_PLATFORM=offscreen` при импорте, поэтому
  `discover -s tests` работает без дисплея. `tests/` — без `__init__.py`, модули адресуются
  как `tests.<файл>` (namespace-пакет).
- Изолированная БД: `COSTOFPRINT_DB_PATH=/tmp/x.db python3 main.py`. **Без этой переменной
  приложение пишет в реальный `~/.local/share/CostOfPrint/settings.db`** (на Windows —
  `%APPDATA%`, на macOS — `~/Library/Application Support`). В тестах — `SettingsStore(":memory:")`.
- Проверка запуска без дисплея: `QT_QPA_PLATFORM=offscreen COSTOFPRINT_DB_PATH=/tmp/x.db timeout 5 python3 main.py`.
  Код возврата `124` = окно открылось, процесс жив (это успех).
- Линтера, форматтера, тайп-чекера и CI в репозитории **нет** (нет `pyproject.toml`,
  `setup.cfg`, `.github/`, pre-commit). Единственный автоматический барьер — `unittest`.
- Линтер-маркеры `# noqa: N802 - совместимость с Qt` есть в коде (Qt-методы с большой буквы),
  но самого ruff/flake8 не установлено — не рассчитывайте на них.
- Сборка в тестах не запускается: `tests/test_packaging.py` проверяет спецификацию,
  `tools/build.py --help` и структуру `AppDir`. PyInstaller ставится из
  `requirements-dev.txt`; AppImage требует `appimagetool`, а `.exe` собирается только
  на Windows (кросс-компиляции нет).

## Язык

Весь код, комментарии, docstring, строки интерфейса и README — **по-русски**. Новые
пользовательские строки, документацию и комментарии тоже писать по-русски.
Числа из полей ввода разбирает `models.parse_number` (запятая как десятичный разделитель,
пробелы и неразрывные пробелы как разделители тысяч); вывод денег и процентов — `format.py`.

## Архитектура: что не видно по именам файлов

- `main.py` → `costcalc/app.py:run()`: QApplication, загрузка настроек из БД,
  `set_current_theme`/`set_current_scale`, `build_qss` в stylesheet, иконка, окно, `fit_to_screen`.
- **Тема и масштаб живут в глобальном состоянии** `costcalc/theme.py` (`set_current_theme`,
  `set_current_scale`, `current_palette()`, `scaled()`). Виджеты читают его в момент создания,
  поэтому менять тему/масштаб можно только через `MainWindow.apply_theme()` / `apply_scale()`:
  они пересобирают QSS, делают `unpolish/polish`, ставят шрифт, обновляют размеры и иконки
  навигации. Простой вызов `set_current_*` без `_restyle()` оставит интерфейс со старыми
  цветами и размерами.
- Виджет, зависящий от масштаба, реализует `refresh_scale(self)` — его дёргает
  `MainWindow._refresh_scales()`. Без этого метода элемент не масштабируется.
- Смена темы анимируется: `MainWindow._show_theme_overlay()` кладёт снимок старого окна поверх
  нового вида и плавно растворяет его, а `widgets.Switch` анимирует бегунок. Для программной
  синхронизации тумблера без анимации есть `setChecked(..., animate=False)`.
- Иконки навигации рисуются кодом и читают `current_palette()`, поэтому при смене темы их нужно
  перерисовывать (`_refresh_nav_icons()`).
- Адаптив: сайдбар сжимается при ширине окна < 1060 px, две колонки появляются > 1080 px
  (`costcalc/responsive.py`); `resizeEvent`/`moveEvent` удерживают окно на экране.
- Настройки — frozen dataclass `Settings` (`costcalc/models.py`), в SQLite хранятся как JSON
  по ключу-имени поля. Новое поле = добавить в dataclass: `as_dict`/`from_mapping` и БД
  подхватят его сами, миграция не нужна. Состояние вкладки «Расчёт» — таблица `state`,
  ключ `"calc"` (`calc_page.STATE_KEY`), история калькулятора — ключ `"calculator"`
  (`calculator_page.STATE_KEY`). В `state["calc"]` доставка и прочие расходы лежат в
  `delivery_cost` и `other_costs`, скидка — в `discount_value` и `discount_mode`,
  количество партий — в `batches` (без ключа читается как 1);
  старый ключ `discount` читается как скидка в процентах.
- Автосохранение настроек — `QTimer` на 400 мс (`SAVE_DELAY_MS` в `pages/settings_page.py`),
  плюс кнопки «Сохранить сейчас» и «Сбросить».
- Экспорт расчёта — `costcalc/export.py`: `CalcReport` хранит снимок ввода и настроек,
  а формулы берёт из `calculator.py`, поэтому PDF и CSV совпадают с экраном. CSV пишется
  с `;`, десятичной запятой и `utf-8-sig`; PDF рисуется через `QPdfWriter` (Qt
  импортируется внутри `write_pdf`, чтобы отчёт тестировался без графики). Папка последнего
  сохранения лежит в `state["calc"]["export_dir"]`.
- `CostBreakdown` хранит суммы одной партии, а свойства `total_*` — итоги за все партии
  (себестоимость по статьям, `total_batches_cost`, `total_quantity`, граммы, часы).
  В интерфейсе и отчёте все рубли показываются умноженными на `batches`; проценты,
  удельные значения (`unit_cost`, `cost_per_gram`, `cost_per_hour`, `unit_price`)
  и `CalcReport.margin` остаются на одну деталь/единицу.

## Иконка и Linux-интеграция связаны между собой

- `costcalc/assets/*` — **сгенерированные бинарные файлы в git**. Рисунок живёт в
  `costcalc/icons.py`. После любой правки рисунка: `python3 tools/generate_icons.py`.
- Каждый размер рендерится нативно (`app_icon(size=...)`), а не уменьшением копии 256 px;
  для `< 48 px` включается упрощённый вариант без деталей корпуса и с более жирным знаком.
- В `_draw_dollar` толщина обводки задана в единицах нормализованного бокса и **умножается
  на масштаб**: забыть про это — знак получится втрое жирнее и «зальёт» счётчики буквы
  (такой баг уже был).
- `app.setDesktopFileName("cost-of-print")` в `costcalc/app.py` обязан совпадать с
  `StartupWMClass` в `packaging/cost-of-print.desktop`, иначе панель задач показывает значок
  `python3`. Связку проверяет `tests/test_installer.py::AppIdTests` (по тексту исходника).
- `packaging/cost-of-print.desktop` — шаблон с плейсхолдерами `@LAUNCHER@` и `@ICON_NAME@`;
  их подставляет `tools/install_linux.py`. Значение `Categories` должно содержать **не более
  одной основной категории**, иначе `desktop-file-validate` ругается (и ярлык дублируется в меню).
- **Осторожно с установщиком:** `install_linux.app_dirs()` и `uninstall()` без аргумента
  `home` берут настоящий `Path.home()` и правят реальный `~/.local` (ярлык, 7 иконок, launcher).
  В тестах и экспериментах всегда передавайте `home=<временный каталог>` либо подменяйте
  `HOME`/`XDG_DATA_HOME` — иначе вы удалите рабочую установку приложения.

## Перед сдачей

```bash
python3 -m unittest discover -s tests     # ожидается «Ran 144 tests …» (на Windows 4 известных падения)
QT_QPA_PLATFORM=offscreen COSTOFPRINT_DB_PATH=/tmp/final.db timeout 5 python3 main.py
```

GUI-тест заодно сохраняет скриншоты обеих тем и обеих вкладок в `<tmpdir>/costofprint-shots` —
полезно для визуальной проверки, в `.gitignore` добавлено. `*.db` тоже игнорируется: не
коммитьте локальную базу настроек. Коммит без прямой просьбы пользователя не делайте.

Лицензия — CC BY-NC 4.0: коммерческое использование запрещено, учитывайте это при подборе
зависимостей и в описании.