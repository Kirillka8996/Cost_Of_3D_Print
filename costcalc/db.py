"""Хранение настроек в SQLite3."""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any, Mapping

from .models import Settings

APP_DIR_NAME = "CostOfPrint"
DB_FILE_NAME = "settings.db"
SCHEMA_VERSION = 1


def default_db_path() -> Path:
    """Путь к файлу БД по умолчанию (с учётом ОС)."""
    override = os.environ.get("COSTOFPRINT_DB_PATH")
    if override:
        return Path(override).expanduser()

    if os.name == "nt":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")

    return base / APP_DIR_NAME / DB_FILE_NAME


class SettingsStore:
    """Небольшое хранилище настроек и состояния интерфейса."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else default_db_path()
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.path))
        self._conn.row_factory = sqlite3.Row
        self._create_schema()

    # -- служебное -------------------------------------------------------
    def _create_schema(self) -> None:
        with self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS meta (
                    key   TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS settings (
                    key   TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS state (
                    key   TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            self._conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES ('schema_version', ?)",
                (str(SCHEMA_VERSION),),
            )

    @property
    def schema_version(self) -> int:
        row = self._conn.execute(
            "SELECT value FROM meta WHERE key = 'schema_version'"
        ).fetchone()
        return int(row["value"]) if row else 0

    # -- настройки -------------------------------------------------------
    def load_settings(self) -> Settings:
        rows = self._conn.execute("SELECT key, value FROM settings").fetchall()
        data: dict[str, Any] = {}
        for row in rows:
            try:
                data[row["key"]] = json.loads(row["value"])
            except (TypeError, ValueError):
                continue
        return Settings.from_mapping(data)

    def save_settings(self, settings: Settings) -> None:
        payload = settings.as_dict()
        with self._conn:
            self._conn.executemany(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                [(key, json.dumps(value, ensure_ascii=False)) for key, value in payload.items()],
            )

    def reset_settings(self) -> Settings:
        defaults = Settings()
        with self._conn:
            self._conn.execute("DELETE FROM settings")
        self.save_settings(defaults)
        return defaults

    # -- состояние интерфейса -------------------------------------------
    def load_state(self) -> dict[str, Any]:
        rows = self._conn.execute("SELECT key, value FROM state").fetchall()
        state: dict[str, Any] = {}
        for row in rows:
            try:
                state[row["key"]] = json.loads(row["value"])
            except (TypeError, ValueError):
                continue
        return state

    def save_state(self, state: Mapping[str, Any]) -> None:
        with self._conn:
            self._conn.executemany(
                "INSERT INTO state (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                [(key, json.dumps(value, ensure_ascii=False)) for key, value in state.items()],
            )

    def close(self) -> None:
        try:
            self._conn.close()
        except sqlite3.Error:
            pass

    def __enter__(self) -> "SettingsStore":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()