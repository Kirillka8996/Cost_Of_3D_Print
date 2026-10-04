"""Тесты хранилища настроек в SQLite3."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from costcalc.db import SettingsStore, default_db_path
from costcalc.models import THEME_LIGHT, Settings


class SettingsStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "nested" / "settings.db"
        self.store = SettingsStore(self.path)

    def tearDown(self) -> None:
        self.store.close()
        self._tmp.cleanup()

    def test_creates_database_file(self):
        self.assertTrue(self.path.exists())
        self.assertGreaterEqual(self.store.schema_version, 1)

    def test_defaults_when_empty(self):
        self.assertEqual(self.store.load_settings(), Settings())

    def test_save_and_load_roundtrip(self):
        settings = Settings(
            plastic_spool_price=1990.0,
            plastic_spool_weight=750.0,
            printer_amortization_hour=87.5,
            printer_power_watts=310.0,
            electricity_tariff_kwh=7.12,
            print_speed_grams_per_hour=18.0,
            theme=THEME_LIGHT,
        )
        self.store.save_settings(settings)
        loaded = self.store.load_settings()
        self.assertEqual(loaded, settings)

    def test_partial_update_keeps_other_values(self):
        self.store.save_settings(Settings(printer_amortization_hour=90.0))
        reloaded = self.store.load_settings()
        reloaded = Settings(**{**reloaded.as_dict(), "printer_power_watts": 400.0})
        self.store.save_settings(reloaded)

        result = self.store.load_settings()
        self.assertAlmostEqual(result.printer_amortization_hour, 90.0)
        self.assertAlmostEqual(result.printer_power_watts, 400.0)

    def test_reset_restores_defaults(self):
        self.store.save_settings(Settings(plastic_spool_price=999.0, theme=THEME_LIGHT))
        restored = self.store.reset_settings()
        self.assertEqual(restored, Settings())
        self.assertEqual(self.store.load_settings(), Settings())

    def test_state_roundtrip(self):
        self.store.save_state({"calc": {"grams": 12.5, "markup_mode": "currency"}})
        self.store.save_state({"other": True})
        state = self.store.load_state()
        self.assertEqual(state["calc"], {"grams": 12.5, "markup_mode": "currency"})
        self.assertIs(state["other"], True)

    def test_values_survive_reopen(self):
        self.store.save_settings(Settings(plastic_spool_price=1234.0))
        self.store.close()
        reopened = SettingsStore(self.path)
        self.addCleanup(reopened.close)
        self.assertAlmostEqual(reopened.load_settings().plastic_spool_price, 1234.0)

    def test_corrupted_values_are_ignored(self):
        with self.store._conn:  # noqa: SLF001 - проверка устойчивости к мусору
            self.store._conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                ("plastic_spool_price", "не число"),
            )
        self.assertEqual(self.store.load_settings().plastic_spool_price, Settings().plastic_spool_price)


class DefaultPathTests(unittest.TestCase):
    def test_env_override(self):
        import os

        previous = os.environ.get("COSTOFPRINT_DB_PATH")
        os.environ["COSTOFPRINT_DB_PATH"] = "/tmp/custom-costofprint.db"
        try:
            self.assertEqual(str(default_db_path()), "/tmp/custom-costofprint.db")
        finally:
            if previous is None:
                del os.environ["COSTOFPRINT_DB_PATH"]
            else:
                os.environ["COSTOFPRINT_DB_PATH"] = previous

    def test_default_path_ends_with_db_name(self):
        self.assertTrue(str(default_db_path()).endswith("settings.db"))


if __name__ == "__main__":
    unittest.main()