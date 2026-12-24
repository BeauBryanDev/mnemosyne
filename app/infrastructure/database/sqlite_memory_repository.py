import json
import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import sqlite_vec

from app.domain.models.errors import MemoryNotFoundError
from app.domain.models.memory import Memory
from app.domain.models.search import MemoryFilter, SearchHit, TagCount
from app.infrastructure.database.migrations import migrate
from app.infrastructure.database.schema import SCHEMA

COLUMNS = (
    "id",
    "memory_type",
    "content",
    "transcript",
    "tags",
    "source",
    "metadata",
    "occurred_at",
    "schema_version",
    "created_at",
    "updated_at",
)

# Falls back to the local day the memory was saved; created_at is stored in UTC.
MEMORY_DATE = "COALESCE(m.occurred_at, date(m.created_at, 'localtime'))"


class SqliteMemoryRepository:
    def __init__(self, db_path: Path,
                 model_name: str, 
                 dimensions: int
                 ) -> None:
        self._db_path = db_path
        self._dimensions = dimensions
        db_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("PRAGMA journal_mode = WAL")
            migrate(db, db_path)
            db.executescript(SCHEMA)
            self._check_embedding_model(db, f"{model_name}:{dimensions}")


    def add(self, memory: Memory, embedding: list[float]) -> None:
        row = self._to_row(memory)
        placeholders = ", ".join("?" for _ in COLUMNS)
        with self._connect() as db:
            cursor = db.execute(
                f"INSERT INTO memories ({', '.join(COLUMNS)}) VALUES ({placeholders})",
                [row[column] for column in COLUMNS],
            )
            db.execute(
                "INSERT INTO memory_embeddings (memory_seq, embedding) VALUES (?, ?)",
                (cursor.lastrowid, self._serialize(embedding)),
            )


    def get(self, memory_id: UUID) -> Memory | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM memories WHERE id = ?", (str(memory_id),)
            ).fetchone()
        return self._to_memory(row) if row else None


    def list_recent(
        self, filters: MemoryFilter, limit: int, offset: int = 0
    ) -> list[Memory]:
        where, params = self._where(filters)
        with self._connect() as db:
            rows = db.execute(
                f"SELECT m.* FROM memories m WHERE {where} "
                "ORDER BY m.created_at DESC, m.seq DESC LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
        return [self._to_memory(row) for row in rows]


    def list_all(self) -> list[Memory]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM memories ORDER BY seq").fetchall()
        return [self._to_memory(row) for row in rows]

    def list_tags(self, limit: int) -> list[TagCount]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT t.value AS tag, COUNT(*) AS count "
                "FROM memories m, json_each(m.tags) t "
                "GROUP BY t.value ORDER BY count DESC, tag LIMIT ?",
                (limit,),
            ).fetchall()
        return [TagCount(tag=row["tag"], count=row["count"]) for row in rows]


    def update(self, memory: Memory, embedding: list[float] | None) -> None:
        row = self._to_row(memory)
        columns = [column for column in COLUMNS if column != "id"]
        assignments = ", ".join(f"{column} = ?" for column in columns)
        with self._connect() as db:
            found = db.execute(
                f"UPDATE memories SET {assignments} WHERE id = ? RETURNING seq",
                [*(row[column] for column in columns), row["id"]],
            ).fetchone()
            if found is None:
                raise MemoryNotFoundError(memory.id)
            if embedding is not None:
                db.execute(
                    "UPDATE memory_embeddings SET embedding = ? WHERE memory_seq = ?",
                    (self._serialize(embedding), found["seq"]),
                )


    def delete(self, memory_id: UUID) -> bool:
        with self._connect() as db:
            cursor = db.execute("DELETE FROM memories WHERE id = ?", (str(memory_id),))
            deleted = cursor.rowcount > 0
        if deleted:
            with self._connect() as db:
                db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return deleted


    def search_by_vector(
        self, embedding: list[float], 
        filters: MemoryFilter, 
        limit: int
    ) -> list[SearchHit]:
        where, params = self._where(filters)
        query = (
            "SELECT m.*, 1 - vec_distance_cosine(e.embedding, ?) AS score "
            "FROM memories m JOIN memory_embeddings e ON e.memory_seq = m.seq "
            f"WHERE {where} ORDER BY score DESC LIMIT ?"
        )
        with self._connect() as db:
            rows = db.execute(
                query, [self._serialize(embedding), *params, limit]
            ).fetchall()
        return [self._to_hit(row) for row in rows]


    def search_by_text(
        self, query: str, 
        filters: MemoryFilter, 
        limit: int
    ) -> list[SearchHit]:
        terms = [term for term in re.findall(r"\w+", query) if len(term) > 2]
        if not terms:
            return []
        match = " OR ".join(f'"{term}"' for term in terms)
        where, params = self._where(filters)
        sql = (
            "SELECT m.*, -bm25(memories_fts) AS score "
            "FROM memories_fts JOIN memories m ON m.seq = memories_fts.rowid "
            f"WHERE memories_fts MATCH ? AND {where} ORDER BY score DESC LIMIT ?"
        )
        with self._connect() as db:
            rows = db.execute(sql, [match, *params, limit]).fetchall()
        return [self._to_hit(row) for row in rows]

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self._db_path)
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

    def _check_embedding_model(self, 
                               db: sqlite3.Connection, 
                               model: str) -> None:
        db.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES ('embedding_model', ?)",
            (model,),
        )
        stored = db.execute(
            "SELECT value FROM settings WHERE key = 'embedding_model'"
        ).fetchone()["value"]
        if stored != model:
            raise ValueError(f"Database was built with {stored}, not {model}")

    def _serialize(self, embedding: list[float]) -> bytes:
        if len(embedding) != self._dimensions:
            raise ValueError(f"Expected {self._dimensions} dimensions")
        return sqlite_vec.serialize_float32(embedding)

    @staticmethod
    def _where(filters: MemoryFilter) -> tuple[str, list[str]]:
        clauses = ["1 = 1"]
        params: list[str] = []
        if filters.memory_type:
            clauses.append("m.memory_type = ?")
            params.append(filters.memory_type.value)
        if filters.date_from:
            clauses.append(f"{MEMORY_DATE} >= ?")
            params.append(filters.date_from.isoformat())
        if filters.date_to:
            clauses.append(f"{MEMORY_DATE} <= ?")
            params.append(filters.date_to.isoformat())
        if filters.tag:
            clauses.append("EXISTS (SELECT 1 FROM json_each(m.tags) WHERE value = ?)")
            params.append(filters.tag.strip().lower())
        return " AND ".join(clauses), params

    @staticmethod
    def _timestamp(value: datetime) -> str:
        return value.astimezone(UTC).isoformat(timespec="microseconds")


    def _to_row(self, memory: Memory) -> dict[str, object]:
        row = memory.model_dump(mode="json")
        row["tags"] = json.dumps(memory.tags, ensure_ascii=False)
        row["metadata"] = json.dumps(row["metadata"], ensure_ascii=False)
        row["created_at"] = self._timestamp(memory.created_at)
        row["updated_at"] = self._timestamp(memory.updated_at)
        return row

    @staticmethod
    def _to_memory(row: sqlite3.Row) -> Memory:
        data = {column: row[column] for column in COLUMNS}
        data["tags"] = json.loads(data["tags"])
        data["metadata"] = json.loads(data["metadata"])
        return Memory.model_validate(data)

    def _to_hit(self, row: sqlite3.Row) -> SearchHit:
        return SearchHit(memory=self._to_memory(row), score=row["score"])