import sqlite3
import time
from datetime import UTC, date, datetime

import pytest

from app.domain.models.memory import Memory, MemoryType
from app.domain.models.search import MemoryFilter
from app.infrastructure.database.schema import SCHEMA
from app.infrastructure.database.sqlite_memory_repository import SqliteMemoryRepository

VECTOR = [1.0, 0.0, 0.0]
DEC_20 = date(2026, 12, 20)
DEC_23 = date(2026, 12, 23)
# 19:03 on December 23 in Bogota, already December 24 in UTC.
SAVED_AT = datetime(2026, 12, 24, 0, 3, tzinfo=UTC)


@pytest.fixture
def bogota(monkeypatch):
    with monkeypatch.context() as patch:
        patch.setenv("TZ", "America/Bogota")
        time.tzset()
        yield
    time.tzset()


def on(day):
    return MemoryFilter(date_from=day, date_to=day)


def make(**kwargs):
    return Memory(
        memory_type=MemoryType.EXPERIENCE,
        content="Cena en Barichara",
        created_at=SAVED_AT,
        **kwargs,
    )


def test_date_filter_uses_event_date_everywhere(tmp_path, bogota):
    repo = SqliteMemoryRepository(tmp_path / "test.db", "fake", 3)
    memory = make(occurred_at=DEC_20)
    repo.add(memory, VECTOR)

    assert repo.get(memory.id) == memory
    assert repo.list_recent(on(DEC_20), 5)
    assert repo.search_by_vector(VECTOR, on(DEC_20), 5)
    assert repo.search_by_text("cena", on(DEC_20), 5)
    assert repo.list_recent(on(DEC_23), 5) == []


def test_date_filter_falls_back_to_local_saved_day(tmp_path, bogota):
    repo = SqliteMemoryRepository(tmp_path / "test.db", "fake", 3)
    repo.add(make(), VECTOR)

    assert repo.list_recent(on(DEC_23), 5)
    assert repo.list_recent(on(date(2026, 12, 24)), 5) == []


def test_migrates_version_1_once_and_keeps_memories(tmp_path):
    path = tmp_path / "memories.db"
    backup = tmp_path / "memories.v1-backup.db"
    old_schema = SCHEMA.replace("    occurred_at TEXT,\n", "")
    assert old_schema != SCHEMA
    memory = make()
    with sqlite3.connect(path) as db:
        db.executescript(old_schema)
        db.execute(
            "INSERT INTO memories (id, memory_type, content, source, "
            "schema_version, created_at, updated_at) VALUES (?, ?, ?, ?, 1, ?, ?)",
            (
                str(memory.id),
                "experience",
                memory.content,
                "text",
                SAVED_AT.isoformat(),
                SAVED_AT.isoformat(),
            ),
        )
    db.close()

    repo = SqliteMemoryRepository(path, "fake", 3)
    migrated = repo.get(memory.id)
    assert migrated.content == memory.content
    assert migrated.occurred_at is None
    assert migrated.schema_version == 2
    assert repo.search_by_text("cena", MemoryFilter(), 5)
    assert backup.exists()

    backup.unlink()
    SqliteMemoryRepository(path, "fake", 3)
    assert not backup.exists()
