import sqlite3
import tempfile
import unittest
from contextlib import closing
from decimal import Decimal
from pathlib import Path

from pricing.audit_backup import backup_database, verify_backup
from pricing.portfolio import optimise_portfolio, read_portfolio
from pricing.reviews import ReviewStore

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/portfolio_uk.csv"


class AuditBackupTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.source = self.root / "audit.sqlite3"
        self.destination = self.root / "backup.sqlite3"
        self.plan = optimise_portfolio(
            read_portfolio(FIXTURE.read_text(encoding="utf-8")),
            max_changes=2, minimum_volume_ratio=Decimal(".97"),
        )

    def test_live_wal_backup_keeps_approvals_and_restores_to_new_path(self):
        store = ReviewStore(self.source)
        store.history(self.plan)
        with closing(sqlite3.connect(self.source)) as connection:
            connection.execute("PRAGMA journal_mode=WAL").fetchone()
            connection.execute("BEGIN")
            connection.execute("SELECT count(*) FROM portfolio_reviews").fetchone()
            store.record(self.plan, "Approve", "Reviewer", "Ready for pilot")
            self.assertTrue(self.source.with_suffix(".sqlite3-wal").exists())
            self.assertEqual(backup_database(self.source, self.destination), 1)
            store.record(self.plan, "Hold", "Reviewer", "Waiting for inventory")

        self.assertEqual(verify_backup(self.source), 2)
        self.assertEqual(verify_backup(self.destination), 1)
        restored = self.root / "restored.sqlite3"
        self.assertEqual(backup_database(self.destination, restored), 1)
        self.assertEqual(ReviewStore(restored).approved_csv(self.plan), ReviewStore(self.destination).approved_csv(self.plan))
        self.assertFalse(self.destination.with_suffix(".sqlite3-wal").exists())

    def test_missing_database_and_existing_destination_are_preserved(self):
        with self.assertRaises(sqlite3.Error):
            backup_database(self.source, self.destination)
        self.assertFalse(self.source.exists())
        self.assertFalse(self.destination.exists())
        self.destination.write_text("keep this", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            backup_database(self.source, self.destination)
        self.assertEqual(self.destination.read_text(encoding="utf-8"), "keep this")

    def test_invalid_snapshot_is_never_published(self):
        ReviewStore(self.source).record(self.plan, "Approve", "Reviewer", "")
        with closing(sqlite3.connect(self.source)) as database, database:
            database.execute("UPDATE portfolio_reviews SET snapshot = '{}'")
        with self.assertRaisesRegex(ValueError, "mismatched plan fingerprint"):
            backup_database(self.source, self.destination)
        self.assertFalse(self.destination.exists())
        self.assertEqual(list(self.root.glob(".audit-backup-*")), [])


if __name__ == "__main__":
    unittest.main()
