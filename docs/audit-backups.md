# Back up and recover portfolio reviews

The dashboard saves batch decisions and their exact pricing inputs in a SQLite database. The default path is `data/processed/portfolio_reviews.sqlite3`. Use the active `PRICING_REVIEW_DB` path if you configured one.

## Take a verified snapshot

Run the backup command from the repository root with an existing database and a new destination in an existing directory:

```sh
python -m pricing.audit_backup backup \
  data/processed/portfolio_reviews.sqlite3 \
  data/processed/reviews-backup.sqlite3
python -m pricing.audit_backup verify data/processed/reviews-backup.sqlite3
```

The command uses SQLite's online backup API so you can take a consistent snapshot while the dashboard is running. It checks the database and the stored plan fingerprints before publishing the copy. Choose a new name for each snapshot. The destination directory needs to support hard links. For pilot use, keep verified copies in access-controlled storage separate from the machine that runs the app. Store names, pricing inputs, reviewer identities, and review notes may be sensitive.

## Recover into a fresh database

1. Verify the selected snapshot and confirm its review count.
2. Run the backup command with the verified snapshot as the source and a new path such as `data/processed/reviews-recovered.sqlite3` as the destination.
3. Launch the dashboard with `PRICING_REVIEW_DB` pointing to the recovered file. Review the audit history and reconcile approvals or holds made after the snapshot before exporting prices.

This procedure preserves the original database and backup. Snapshot verification checks internal consistency. It does not establish who made a decision or whether the file is the newest copy.
