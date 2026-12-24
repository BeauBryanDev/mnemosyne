from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.application.usecases.memory_usecases import MemoryUseCases
from app.infrastructure.database.sqlite_memory_repository import SqliteMemoryRepository
from app.main import create_app


class FakeEmbeddings:
    model_name = "fake"
    dimensions = 3

    def embed_document(self, text):
        return [1.0, 0.0, 0.0]

    def embed_query(self, text):
        return [1.0, 0.0, 0.0]


@pytest.fixture
def client(tmp_path):
    repository = SqliteMemoryRepository(tmp_path / "test.db", "fake", 3)
    app = create_app(MemoryUseCases(repository, FakeEmbeddings()))
    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        yield client


def create(client, content="Cena en Barichara", **fields):
    body = {"content": content, "memory_type": "experience", **fields}
    response = client.post("/api/memories", json=body)
    assert response.status_code == 201
    return response.json()


def test_memory_lifecycle(client):
    memory = create(client, tags=["Viaje"], occurred_at="2026-12-20")
    url = f"/api/memories/{memory['id']}"
    assert client.get(url).json() == memory

    updated = client.patch(url, json={"content": "Cena en Tunja"}).json()
    assert updated["content"] == "Cena en Tunja"
    assert updated["occurred_at"] == "2026-12-20"
    assert client.get("/api/tags").json() == [{"tag": "viaje", "count": 1}]

    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404


def test_search_with_filters(client):
    memory = create(client, occurred_at="2026-12-20")
    create(client, content="Cena en Bogota", occurred_at="2026-12-23")
    day = {"date_from": "2026-12-20", "date_to": "2026-12-20"}
    hits = client.post("/api/memories/search", json={"query": "cena", "filters": day})
    assert [hit["memory"]["id"] for hit in hits.json()] == [memory["id"]]


def test_pagination_covers_everything_once(client):
    ids = [create(client, content=f"memory {n}")["id"] for n in range(5)]
    pages = [
        client.get("/api/memories", params={"limit": 2, "offset": offset}).json()
        for offset in (0, 2, 4, 6)
    ]
    assert [memory["id"] for page in pages for memory in page] == ids[::-1]


@pytest.mark.parametrize(
    "body",
    [
        {"content": "   ", "memory_type": "fact"},
        {"content": "x", "memory_type": "secret"},
        {"content": "x", "memory_type": "fact", "id": "1"},
    ],
)
def test_rejects_invalid_memories(client, body):
    assert client.post("/api/memories", json=body).status_code == 422


def test_unknown_memory_is_404(client):
    url = f"/api/memories/{uuid4()}"
    assert client.patch(url, json={"content": "x"}).status_code == 404
    assert client.delete(url).status_code == 404


def test_blocks_other_websites(client):
    evil = {"Origin": "https://evil.example"}
    rebinding = client.get("/api/memories", headers={"Host": "evil.example"})
    assert rebinding.status_code == 400

    # What a browser can send across origins without a preflight request.
    simple = client.post(
        "/api/memories",
        content='{"content": "planted", "memory_type": "fact"}',
        headers={**evil, "Content-Type": "text/plain"},
    )
    assert simple.status_code == 422

    preflight = client.options(
        "/api/memories", headers={**evil, "Access-Control-Request-Method": "POST"}
    )
    assert preflight.status_code == 405
    assert "access-control-allow-origin" not in client.get(
        "/api/memories", headers=evil
    ).headers
    assert client.get("/api/memories").json() == []


def test_patch_null_clears_only_the_event_date(client):
    memory = create(client, occurred_at="2026-12-20")
    url = f"/api/memories/{memory['id']}"
    kept = client.patch(url, json={"tags": ["viaje"]}).json()
    assert kept["occurred_at"] == "2026-12-20"
    cleared = client.patch(url, json={"occurred_at": None}).json()
    assert cleared["occurred_at"] is None
    assert cleared["content"] == memory["content"]


def test_export_includes_every_memory(client):
    created = [create(client, content=f"memory {n}") for n in range(60)]
    response = client.get("/api/export")
    assert response.json()["memories"] == created
    assert "attachment" in response.headers["content-disposition"]
