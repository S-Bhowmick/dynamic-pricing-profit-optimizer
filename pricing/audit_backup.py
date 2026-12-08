"""Back up and verify the portfolio review database."""

import argparse
import hashlib
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile


def open_readonly(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)


def verify_backup(path: Path) -> int:
    """Return the review count after checking database and snapshot integrity."""
    with closing(open_readonly(path)) as database:
        integrity = database.execute("PRAGMA integrity_check").fetchall()
        if integrity != [("ok",)]:
            raise ValueError("SQLite integrity check failed.")
        rows = database.execute("""
            SELECT id, plan_id, snapshot, decision, reviewer, note, created_utc
            FROM portfolio_reviews ORDER BY id
        """)
        count = 0
        for review_id, plan_id, snapshot, decision, reviewer, note, created_utc in rows:
            if not isinstance(snapshot, str) or hashlib.sha256(snapshot.encode()).hexdigest() != plan_id:
                raise ValueError(f"Review {review_id} has a mismatched plan fingerprint.")
            if decision not in ("Approve", "Hold", "Decline") or not reviewer or note is None or not created_utc:
                raise ValueError(f"Review {review_id} has invalid decision details.")
            count += 1
    return count


def backup_database(source: Path, destination: Path) -> int:
    """Publish a verified SQLite snapshot at a new path without overwriting files."""
    if source.resolve() == destination.resolve():
        raise ValueError("Choose a different path for the backup.")
    if destination.exists():
        raise FileExistsError(f"Backup destination already exists: {destination}")
    temporary = None
    deadline = time.monotonic() + 30

    def check_deadline(status: int, remaining: int, total: int) -> None:
        if time.monotonic() > deadline:
            raise TimeoutError("The backup timed out. Retry when the database is less busy.")

    try:
        with closing(open_readonly(source)) as live:
            with NamedTemporaryFile(dir=destination.parent, prefix=".audit-backup-", delete=False) as file:
                temporary = Path(file.name)
            with closing(sqlite3.connect(temporary)) as backup:
                live.backup(backup, pages=256, progress=check_deadline, sleep=0.1)
                # Publish a self-contained database, including when the source uses WAL.
                backup.execute("PRAGMA journal_mode=DELETE").fetchone()
        count = verify_backup(temporary)
        with temporary.open("rb+") as file:
            os.fsync(file.fileno())
        os.link(temporary, destination)
        return count
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    backup = commands.add_parser("backup", help="Save a verified snapshot to a new file")
    backup.add_argument("source", type=Path)
    backup.add_argument("destination", type=Path)
    verify = commands.add_parser("verify", help="Check a database and its review snapshots")
    verify.add_argument("path", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "backup":
            count = backup_database(args.source, args.destination)
            print(f"Backed up {count} review record(s) to {args.destination}")
        else:
            count = verify_backup(args.path)
            print(f"Verified {count} review record(s) in {args.path}")
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"Audit backup error: {error}\n")


if __name__ == "__main__":
    main()
