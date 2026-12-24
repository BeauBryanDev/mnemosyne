
from datetime import UTC, date, datetime, timedelta

import pytest

from app.domain.models.memory import Memory, MemoryType
from app.domain.models.search import MemoryFilter
from app.infrastructure.database.sqlite_memory_repository import SqliteMemoryRepository


@pytest.fixture
def repo(tmp_path):
    return SqliteMemoryRepository(tmp_path / "test.db", "fake", 3)


def make(content, **kwargs):
    return Memory(memory_type=MemoryType.THOUGHT, content=content, **kwargs)


def test_add_and_get_round_trip(repo):
    memory = make("La reflexión es útil", tags=["Filosofía"], metadata={"place": "Tunja"})
    repo.add(memory, [1.0, 0.0, 0.0])
    assert repo.get(memory.id) == memory


def test_vector_search_orders_by_similarity(repo):
    near, far = make("near"), make("far")
    repo.add(far, [0.0, 1.0, 0.0])
    repo.add(near, [1.0, 0.0, 0.0])
    hits = repo.search_by_vector([1.0, 0.0, 0.0], MemoryFilter(), 5)
    assert [hit.memory.id for hit in hits] == [near.id, far.id]


def test_text_search_ignores_accents_and_fts_syntax(repo):
    repo.add(make("La reflexión es útil"), [1.0, 0.0, 0.0])
    assert repo.search_by_text('reflexion" OR (', MemoryFilter(), 5)
    assert repo.search_by_text("??", MemoryFilter(), 5) == []


def test_filters(repo):
    old = make("old", created_at=datetime.now(UTC) - timedelta(days=10))
    new = make("new", tags=["work"])
    repo.add(old, [1.0, 0.0, 0.0])
    repo.add(new, [1.0, 0.0, 0.0])
    recent = MemoryFilter(date_from=date.today() - timedelta(days=1))
    assert [m.id for m in repo.list_recent(recent, 5)] == [new.id]
    assert [m.id for m in repo.list_recent(MemoryFilter(tag="WORK"), 5)] == [new.id]


def test_list_tags_counts_most_used_first(repo):
    assert repo.list_tags(5) == []
    repo.add(make("one", tags=["viaje", "café"]), [1.0, 0.0, 0.0])
    repo.add(make("two", tags=["viaje", "arte"]), [1.0, 0.0, 0.0])
    repo.add(make("three"), [1.0, 0.0, 0.0])

    counts = [(item.tag, item.count) for item in repo.list_tags(5)]
    assert counts == [("viaje", 2), ("arte", 1), ("café", 1)]
    assert len(repo.list_tags(1)) == 1


def test_update_refreshes_text_index(repo):
    memory = make("cafe amargo")
    repo.add(memory, [1.0, 0.0, 0.0])
    memory.content = "chocolate dulce"
    repo.update(memory, None)
    assert repo.search_by_text("amargo", MemoryFilter(), 5) == []
    assert repo.search_by_text("chocolate", MemoryFilter(), 5)


def test_delete_removes_every_trace(repo, tmp_path):
    memory = make("secretoirrepetible")
    repo.add(memory, [1.0, 0.0, 0.0])
    assert repo.delete(memory.id)
    assert not repo.delete(memory.id)
    assert repo.search_by_vector([1.0, 0.0, 0.0], MemoryFilter(), 5) == []
    for file in tmp_path.iterdir():
        assert b"secretoirrepetible" not in file.read_bytes()


def test_rejects_a_different_embedding_model(tmp_path):
    SqliteMemoryRepository(tmp_path / "a.db", "one", 3)
    with pytest.raises(ValueError):
        SqliteMemoryRepository(tmp_path / "a.db", "two", 3)
