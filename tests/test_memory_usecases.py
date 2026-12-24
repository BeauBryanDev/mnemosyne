
from uuid import uuid4

import pytest

from app.application.usecases.memory_usecases import MemoryUseCases
from app.domain.models.errors import MemoryNotFoundError
from app.domain.models.memory import MemoryType
from app.infrastructure.database.sqlite_memory_repository import SqliteMemoryRepository


class FakeEmbeddings:
    model_name = "fake"
    dimensions = 3

    def __init__(self):
        self.document_calls = 0

    def embed_document(self, text):
        self.document_calls += 1
        return self._vector(text)

    def embed_query(self, text):
        return self._vector(text)

    def _vector(self, text):
        if "prudencia" in text or "prudentes" in text:
            return [1.0, 0.0, 0.0]
        if "arroz" in text:
            return [0.0, 1.0, 0.0]
        return [0.0, 0.0, 1.0]


@pytest.fixture
def embeddings():
    return FakeEmbeddings()


@pytest.fixture
def usecases(tmp_path, embeddings):
    repository = SqliteMemoryRepository(tmp_path / "test.db", "fake", 3)
    return MemoryUseCases(repository, embeddings)


def test_search_returns_only_relevant_memories(usecases):
    wise = usecases.save("Los callados son prudentes", MemoryType.THOUGHT)
    usecases.save("Comprar arroz", MemoryType.FACT)
    hits = usecases.search("que pienso sobre la prudencia")
    assert [hit.memory.id for hit in hits] == [wise.id]


def test_search_with_no_evidence_is_empty(usecases):
    usecases.save("Comprar arroz", MemoryType.FACT)
    assert usecases.search("que pienso sobre los viajes") == []
    assert usecases.search("   ") == []


def test_update_embeds_again_only_when_content_changes(usecases, embeddings):
    memory = usecases.save("Comprar arroz", MemoryType.FACT)
    usecases.update(memory.id, tags=["Mercado"])
    assert embeddings.document_calls == 1
    updated = usecases.update(memory.id, content="Comprar arroz integral")
    assert embeddings.document_calls == 2
    assert updated.tags == ["mercado"]
    assert updated.updated_at > memory.updated_at


def test_update_replaces_metadata_without_embedding(usecases, embeddings):
    memory = usecases.save(
        "Comprar arroz", MemoryType.FACT, metadata={"shop": "Exito"}
    )
    usecases.update(memory.id, tags=["mercado"])
    assert usecases.get(memory.id).metadata == {"shop": "Exito"}

    usecases.update(memory.id, metadata={"city": "Armenia"})
    assert usecases.get(memory.id).metadata == {"city": "Armenia"}

    usecases.update(memory.id, metadata={})
    assert usecases.get(memory.id).metadata == {}
    assert embeddings.document_calls == 1


def test_missing_memory_raises(usecases):
    with pytest.raises(MemoryNotFoundError):
        usecases.delete(uuid4())
    with pytest.raises(MemoryNotFoundError):
        usecases.update(uuid4(), content="x")
