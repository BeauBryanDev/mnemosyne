import sqlite3
from contextlib import closing
from pathlib import Path


def migrate(db: sqlite3.Connection, db_path: Path) -> None:
    """Upgrade a version 1 database, which has no occurred_at column."""
    if not _needs_occurred_at(db):
        return

    db.execute("BEGIN IMMEDIATE")
    # Checked again under the lock: another process may have migrated first.
    if _needs_occurred_at(db):
        _backup(db_path)
        db.execute("ALTER TABLE memories ADD COLUMN occurred_at TEXT")
        db.execute("UPDATE memories SET schema_version = 2")
    db.commit()


def _needs_occurred_at(db: sqlite3.Connection) -> bool:
    columns = {row["name"] for row in db.execute("PRAGMA table_info(memories)")}
    return bool(columns) and "occurred_at" not in columns


def _backup(db_path: Path) -> None:
    target_path = db_path.with_name(f"{db_path.stem}.v1-backup.db")
    target_path.touch(mode=0o600)
    with (
        closing(sqlite3.connect(db_path)) as source,
        closing(sqlite3.connect(target_path)) as target,
    ):
        source.backup(target)
