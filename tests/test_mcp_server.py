
import pytest
from mcp.client import Client

from app.application.usecases.memory_usecases import MemoryUseCases
from app.infrastructure.database.sqlite_memory_repository import (
    SqliteMemoryRepository,
)
from app.infrastructure.mcp.server import create_server


class FakeEmbeddings:
    model_name = "fake"
    dimensions = 3

    def embed_document(self, text: str) -> list[float]:
        return [1.0, 0.0, 0.0]

    def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0, 0.0]


@pytest.fixture
def server(tmp_path):
    repository = SqliteMemoryRepository(tmp_path / "test.db", "fake", 3)
    return create_server(MemoryUseCases(repository, FakeEmbeddings()))


@pytest.mark.asyncio
async def test_exposes_tools_and_marks_delete_as_destructive(server):
    async with Client(server) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}

    assert set(tools) == {
        "save_memory",
        "search_memories",
        "list_memories",
        "list_tags",
        "get_memory",
        "update_memory",
        "delete_memory",
    }
    assert tools["delete_memory"].annotations.destructive_hint is True
    assert tools["search_memories"].annotations.read_only_hint is True
    assert tools["list_tags"].annotations.read_only_hint is True


@pytest.mark.asyncio
async def test_memory_lifecycle(server):
    async with Client(server) as client:
        saved = await client.call_tool(
            "save_memory",
            {
                "content": "Visite Barichara",
                "memory_type": "experience",
                "tags": ["Viaje"],
            },
        )
        memory_id = saved.structured_content["id"]

        found = await client.call_tool(
            "search_memories", {"query": "Barichara", "tag": "Viaje"}
        )
        assert found.structured_content["result"][0]["id"] == memory_id

        updated = await client.call_tool(
            "update_memory", {"memory_id": memory_id, "content": "Visite Tunja"}
        )
        assert updated.structured_content["content"] == "Visite Tunja"

        await client.call_tool("delete_memory", {"memory_id": memory_id})
        missing = await client.call_tool("get_memory", {"memory_id": memory_id})

    assert missing.is_error
    assert "does not exist" in missing.content[0].text


@pytest.mark.asyncio
async def test_update_metadata_and_list_tags(server):
    async with Client(server) as client:
        saved = await client.call_tool(
            "save_memory",
            {
                "content": "Visite Barichara",
                "memory_type": "experience",
                "tags": ["Viaje"],
            },
        )
        updated = await client.call_tool(
            "update_memory",
            {
                "memory_id": saved.structured_content["id"],
                "metadata": {"place": "Barichara"},
            },
        )
        tags = await client.call_tool("list_tags", {})

    assert updated.structured_content["metadata"] == {"place": "Barichara"}
    assert updated.structured_content["content"] == "Visite Barichara"
    assert tags.structured_content["result"] == [{"tag": "viaje", "count": 1}]


@pytest.mark.asyncio
async def test_rejects_invalid_arguments(server):
    async with Client(server) as client:
        result = await client.call_tool(
            "save_memory", {"content": "x", "memory_type": "secret"}
        )

    assert result.is_error


@pytest.mark.asyncio
async def test_occurred_at_can_be_set_later_and_filtered(server):
    day = "2026-12-20"
    async with Client(server) as client:
        saved = await client.call_tool(
            "save_memory", {"content": "Cena en Barichara", "memory_type": "experience"}
        )
        assert saved.structured_content["occurred_at"] is None

        await client.call_tool(
            "update_memory",
            {"memory_id": saved.structured_content["id"], "occurred_at": day},
        )
        found = await client.call_tool(
            "search_memories", {"query": "cena", "date_from": day, "date_to": day}
        )

    assert found.structured_content["result"][0]["occurred_at"] == day
