"""Local SQLite history and approval-gated price exports for portfolio plans."""

import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from pricing.portfolio import PortfolioPlan, fingerprint, prices_csv

DECISIONS = ("Approve", "Hold", "Decline")


class ReviewStore:
    def __init__(self, path: Path):
        self.path = path

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        database = sqlite3.connect(self.path, timeout=5)
        database.row_factory = sqlite3.Row
        return database

    def _initialise(self, database: sqlite3.Connection) -> None:
        database.execute("""
            CREATE TABLE IF NOT EXISTS portfolio_reviews (
                id INTEGER PRIMARY KEY,
                plan_id TEXT NOT NULL,
                snapshot TEXT NOT NULL,
                decision TEXT NOT NULL CHECK (decision IN ('Approve', 'Hold', 'Decline')),
                reviewer TEXT NOT NULL,
                note TEXT NOT NULL,
                created_utc TEXT NOT NULL
            )
        """)
        database.execute("CREATE INDEX IF NOT EXISTS reviews_by_plan ON portfolio_reviews(plan_id, id)")

    def record(self, plan: PortfolioPlan, decision: str, reviewer: str, note: str) -> None:
        reviewer, note = reviewer.strip(), note.strip()
        if decision not in DECISIONS or not reviewer or len(reviewer) > 80 or len(note) > 500:
            raise ValueError("Use a valid decision, reviewer name, and a note up to 500 characters.")
        if decision == "Approve" and not plan.changed:
            raise ValueError("This plan contains no price changes to approve.")
        snapshot = plan.snapshot()
        plan_id = fingerprint(snapshot)
        with closing(self._connect()) as database, database:
            self._initialise(database)
            database.execute("BEGIN IMMEDIATE")
            latest = database.execute(
                "SELECT decision, reviewer, note FROM portfolio_reviews WHERE plan_id = ? ORDER BY id DESC LIMIT 1",
                (plan_id,),
            ).fetchone()
            if latest is None or tuple(latest) != (decision, reviewer, note):
                database.execute("""
                    INSERT INTO portfolio_reviews
                        (plan_id, snapshot, decision, reviewer, note, created_utc)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (plan_id, snapshot, decision, reviewer, note, datetime.now(timezone.utc).isoformat()))

    def history(self, plan: PortfolioPlan) -> list[dict]:
        plan_id = fingerprint(plan.snapshot())
        with closing(self._connect()) as database, database:
            self._initialise(database)
            rows = database.execute("""
                SELECT decision, reviewer, note, created_utc FROM portfolio_reviews
                WHERE plan_id = ? ORDER BY id DESC
            """, (plan_id,))
            return [dict(row) for row in rows]

    def approved_csv(self, plan: PortfolioPlan) -> str:
        history = self.history(plan)
        if not history or history[0]["decision"] != "Approve" or not plan.changed:
            raise ValueError("The current plan must be approved before exporting price changes.")
        return prices_csv(plan)

    def recent(self, limit: int = 25) -> list[dict]:
        with closing(self._connect()) as database, database:
            self._initialise(database)
            rows = database.execute("""
                SELECT id, plan_id, decision, reviewer, note, created_utc
                FROM portfolio_reviews ORDER BY id DESC LIMIT ?
            """, (limit,))
            return [dict(row) for row in rows]

    def snapshot_for_review(self, review_id: int) -> str:
        with closing(self._connect()) as database, database:
            self._initialise(database)
            row = database.execute(
                "SELECT snapshot FROM portfolio_reviews WHERE id = ?", (review_id,)
            ).fetchone()
        if row is None:
            raise ValueError("Review record was not found.")
        return row["snapshot"]
