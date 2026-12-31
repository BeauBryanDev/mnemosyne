import json
import re
import sqlite3
from pathlib import Path

import sqlite_vec

from app.domain.models.note import (
    FileStamp,
    Note,
    NoteInfo,
    SectionHit,
    SkippedNote,
    SkipReason,
)
from app.infrastructure.database.connection import connect
from app.infrastructure.obsidian.vault import link_key

# Raise it when notes are parsed, split or filtered differently.
INDEX_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS files (
    path TEXT PRIMARY KEY,
    modified_ns INTEGER NOT NULL,
    size INTEGER NOT NULL,
    skip_reason TEXT
);

CREATE TABLE IF NOT EXISTS notes (
    path TEXT PRIMARY KEY REFERENCES files(path) ON DELETE CASCADE,
    link_key TEXT NOT NULL,
    title TEXT NOT NULL,
    folder TEXT NOT NULL,
    tags TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS links (
    source TEXT NOT NULL REFERENCES notes(path) ON DELETE CASCADE,
    target_key TEXT NOT NULL,
    PRIMARY KEY (source, target_key)
);

CREATE TABLE IF NOT EXISTS sections (
    id INTEGER PRIMARY KEY,
    path TEXT NOT NULL REFERENCES notes(path) ON DELETE CASCADE,
    heading TEXT NOT NULL,
    text TEXT NOT NULL,
    embedding BLOB NOT NULL
);

CREATE INDEX IF NOT EXISTS sections_by_path ON sections(path);

CREATE VIRTUAL TABLE IF NOT EXISTS sections_fts USING fts5(
    title, heading, tags, text,
    tokenize='unicode61 remove_diacritics 2'
);

INSERT INTO sections_fts (sections_fts, rank) VALUES ('secure-delete', 1);
"""

# A link may name just the note or include some of its folders.
LINK_MATCHES = (
    "(n.link_key = l.target_key OR "
    "substr(n.link_key, -length(l.target_key) - 1) = '/' || l.target_key)"
)


class SqliteNoteIndex:
    """A disposable copy of the notes, in its own file, apart from the memories."""

    def __init__(self, db_path: Path, source: str) -> None:
        """`source` names the vault and embedding model; a new one starts over."""
        self._db_path = db_path
        db_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with connect(db_path) as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.executescript(SCHEMA)
            self._start_over_if_needed(db, f"v{INDEX_VERSION}:{source}")


    def stamps(self) -> dict[str, FileStamp]:
        with connect(self._db_path) as db:
            rows = db.execute("SELECT * FROM files").fetchall()
        return {row["path"]: FileStamp(row["modified_ns"], row["size"]) for row in rows}


    def put(self, 
            note: Note, 
            stamp: FileStamp, 
            embeddings: list[list[float]]
            ) -> None:
        info = note.info
        tags = json.dumps(info.tags, ensure_ascii=False)
        with connect(self._db_path) as db:
            db.execute("BEGIN IMMEDIATE")
            self._remove(db, info.path)
            self._add_file(db, info.path, stamp, None)
            db.execute(
                "INSERT INTO notes VALUES (?, ?, ?, ?, ?)",
                (info.path, link_key(info.path), info.title, info.folder, tags),
            )
            db.executemany(
                "INSERT INTO links VALUES (?, ?)",
                [(info.path, target) for target in note.links],
            )
            for section, embedding in zip(note.sections, embeddings, strict=True):
                cursor = db.execute(
                    "INSERT INTO sections (path, heading, text, embedding) "
                    "VALUES (?, ?, ?, ?)",
                    (
                        info.path,
                        section.heading,
                        section.text,
                        sqlite_vec.serialize_float32(embedding),
                    ),
                )
                db.execute(
                    "INSERT INTO sections_fts (rowid, title, heading, tags, text) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (
                        cursor.lastrowid,
                        info.title,
                        section.heading,
                        " ".join(info.tags),
                        section.text,
                    ),
                )


    def skip(self, 
             path: str, 
             stamp: FileStamp, 
             reason: SkipReason
             ) -> None:
        with connect(self._db_path) as db:
            db.execute("BEGIN IMMEDIATE")
            self._remove(db, path)
            self._add_file(db, path, stamp, reason)
        self._forget_old_pages()


    def remove(self, path: str) -> None:
        with connect(self._db_path) as db:
            db.execute("BEGIN IMMEDIATE")
            self._remove(db, path)
        self._forget_old_pages()


    def list_notes(self) -> list[NoteInfo]:
        with connect(self._db_path) as db:
            rows = db.execute("SELECT * FROM notes ORDER BY path").fetchall()
        return [self._to_info(row) for row in rows]


    def list_skipped(self) -> list[SkippedNote]:
        with connect(self._db_path) as db:
            rows = db.execute(
                "SELECT path, skip_reason FROM files "
                "WHERE skip_reason IS NOT NULL ORDER BY path"
            ).fetchall()
        return [
            SkippedNote(row["path"], SkipReason(row["skip_reason"])) for row in rows
        ]


    def links_from(self, path: str) -> list[NoteInfo]:
        return self._linked(
            f"JOIN notes n ON {LINK_MATCHES} WHERE l.source = ? AND n.path != l.source",
            path,
        )


    def links_to(self, path: str) -> list[NoteInfo]:
        with connect(self._db_path) as db:
            rows = db.execute(
                "SELECT DISTINCT s.* FROM notes n "
                f"JOIN links l ON {LINK_MATCHES} JOIN notes s ON s.path = l.source "
                "WHERE n.path = ? AND s.path != n.path ORDER BY s.path",
                (path,),
            ).fetchall()
        return [self._to_info(row) for row in rows]


    def search_by_vector(
                self, 
                embedding: list[float], 
                paths: list[str], 
                limit: int
            ) -> list[SectionHit]:
        # vec_distance_cosine = 1 - (q · s) / (|q| * |s|)
        # score   = 1 - distance = (q · s) / (|q| * |s|)
        return self._search(
            "1 - vec_distance_cosine(s.embedding, ?) AS score "
            "FROM sections s JOIN notes n ON n.path = s.path WHERE 1 = 1",
            sqlite_vec.serialize_float32(embedding),
            paths,
            limit,
        )


    def search_by_text(
        self, 
        query: str, 
        paths: list[str], 
        limit: int
    ) -> list[SectionHit]:
        terms = [term for term in re.findall(r"\w+", query) if len(term) > 2]
        if not terms:
            return []
        return self._search(
            "-bm25(sections_fts, 4.0, 2.0, 2.0, 1.0) AS score "
            "FROM sections_fts JOIN sections s ON s.id = sections_fts.rowid "
            "JOIN notes n ON n.path = s.path WHERE sections_fts MATCH ?",
            " OR ".join(f'"{term}"' for term in terms),
            paths,
            limit,
        )


    def _search(
        self, 
        query: str, 
        value: object, 
        paths: list[str], 
        limit: int
    ) -> list[SectionHit]:
        with connect(self._db_path) as db:
            rows = db.execute(
                f"SELECT n.*, s.id, s.heading, s.text, {query} "
                "AND n.path IN (SELECT value FROM json_each(?)) "
                "ORDER BY score DESC LIMIT ?",
                (value, json.dumps(paths), limit),
            ).fetchall()
        return [
            SectionHit(
                section_id=row["id"],
                note=self._to_info(row),
                heading=row["heading"],
                text=row["text"],
                score=row["score"],
            )
            for row in rows
        ]


    def _linked(self, condition: str, path: str) -> list[NoteInfo]:
        with connect(self._db_path) as db:
            rows = db.execute(
                f"SELECT DISTINCT n.* FROM links l {condition} ORDER BY n.path", (path,)
            ).fetchall()
        return [self._to_info(row) for row in rows]

    def _forget_old_pages(self) -> None:
        with connect(self._db_path) as db:
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")


    @staticmethod
    def _start_over_if_needed(db: sqlite3.Connection, source: str) -> None:
        stored = db.execute("SELECT value FROM settings WHERE key = 'source'").fetchone()
        if stored and stored["value"] == source:
            return
        db.execute("DELETE FROM sections_fts")
        db.execute("DELETE FROM files")
        db.execute("INSERT OR REPLACE INTO settings VALUES ('source', ?)", (source,))


    @staticmethod
    def _add_file(
        db: sqlite3.Connection, 
        path: str, 
        stamp: FileStamp, 
        reason: SkipReason | None
    ) -> None:
        db.execute(
            "INSERT INTO files VALUES (?, ?, ?, ?)",
            (path, stamp.modified_ns, stamp.size, reason),
        )


    @staticmethod
    def _remove(db: sqlite3.Connection, path: str) -> None:
        db.execute(
            "DELETE FROM sections_fts WHERE rowid IN "
            "(SELECT id FROM sections WHERE path = ?)",
            (path,),
        )
        db.execute("DELETE FROM files WHERE path = ?", (path,))


    @staticmethod
    def _to_info(row: sqlite3.Row) -> NoteInfo:
        return NoteInfo(
            path=row["path"],
            title=row["title"],
            folder=row["folder"],
            tags=tuple(json.loads(row["tags"])),
        )
