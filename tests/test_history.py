import gzip
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from src.iatb_fan import record_snapshot


class HistoryTests(unittest.TestCase):
    def sample(self):
        return {
            "temperature": 66.5,
            "load": 12.3,
            "fan": {
                "label": "Exhaust",
                "rpm": 2001,
                "min": 2000,
                "max": 6200,
                "output": 2000,
                "manual": 1,
            },
            "percent": 66.5,
            "target": 4123,
            "segment": "P2 → P3",
            "mbpfan": "active",
            "curve_error": None,
        }

    def test_records_sample_in_daily_sqlite_database(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            directory = Path(temp_dir)
            when = datetime(2026, 12, 24, 19, 30, 0)
            db_path = record_snapshot(self.sample(), directory, when)

            self.assertEqual(db_path.name, "iatb-fan-2026-12-24.db")
            with sqlite3.connect(db_path) as connection:
                row = connection.execute(
                    "SELECT cpu_temp_c, fan_rpm, target_rpm, mbpfan_state FROM samples"
                ).fetchone()
            self.assertEqual(row, (66.5, 2001, 4123, "active"))

    def test_previous_day_database_is_gzipped(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            directory = Path(temp_dir)
            old_db = directory / "iatb-fan-2026-12-23.db"
            old_db.write_bytes(b"old database bytes")

            record_snapshot(
                self.sample(), directory, datetime(2026, 12, 24, 0, 1, 0)
            )

            archive = directory / "iatb-fan-2026-12-23.db.gz"
            self.assertTrue(archive.exists())
            self.assertFalse(old_db.exists())
            with gzip.open(archive, "rb") as compressed:
                self.assertEqual(compressed.read(), b"old database bytes")

    def test_existing_archive_is_not_overwritten_or_source_deleted(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            directory = Path(temp_dir)
            old_db = directory / "iatb-fan-2026-12-23.db"
            archive = directory / "iatb-fan-2026-12-23.db.gz"
            old_db.write_bytes(b"database")
            archive.write_bytes(b"keep this archive")

            record_snapshot(
                self.sample(), directory,
                datetime(2026, 12, 24, 0, 1, tzinfo=timezone.utc)
            )

            self.assertTrue(old_db.exists())
            self.assertEqual(archive.read_bytes(), b"keep this archive")


if __name__ == "__main__":
    unittest.main()
