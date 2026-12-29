import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import sqlite_vec

# loads the Extension, which is what makes vec_distance_cosine available in SQL.

@contextmanager
def connect(db_path: Path) -> Iterator[sqlite3.Connection]:
    """One transaction: committed at the end, or rolled back on any error."""
    db = sqlite3.connect(db_path)
    try:
        db.row_factory = sqlite3.Row
        db.enable_load_extension(True)
        sqlite_vec.load(db)
        db.enable_load_extension(False)
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA secure_delete = ON")
        with db:
            yield db
    finally:
        db.close()
