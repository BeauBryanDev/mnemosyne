import json
from types import SimpleNamespace

import httpx2
import pytest
from loguru import logger
from openai import OpenAI

from app.application.agent.memory_agent import MemoryAgent
from app.bootstrap import build_web_search
from app.core.config import Settings
from app.domain.models.errors import WebSearchError
from app.domain.models.web import WebAnswer, WebSource
from app.infrastructure.openai.realtime_voice import OpenAIRealtimeVoice
from app.infrastructure.openai.web_search import OpenAIWebSearch

SECRET = "sk-test-secret"
QUERY = "capital of Australia"
URL = "https://example.com/canberra"


def make_search(handler):
    transport = httpx2.MockTransport(handler)
    client = OpenAI(
        api_key=SECRET, http_client=httpx2.Client(transport=transport)
    )
    return OpenAIWebSearch(client)


def provider_answer(text):
    citation = {
        "type": "url_citation",
        "start_index": 0,
        "end_index": 8,
        "title": "Canberra",
        "url": URL,
    }
    part = {
        "type": "output_text",
        "text": text,
        "annotations": [citation, citation],
    }
    message = {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "status": "completed",
        "content": [part],
    }
    return {
        "id": "resp_1",
        "object": "response",
        "created_at": 0,
        "model": "test",
        "status": "completed",
        "output": [message],
    }


class FakeWeb:
    def __init__(self, error=None):
        self.error = error
        self.queries = []

    def search(self, query):
        self.queries.append(query)
        if self.error:
            raise self.error
        source = WebSource(title="Canberra", url=URL)
        return WebAnswer(text="Canberra.", sources=[source])


class FakeMemories:
    def __init__(self):
        self.saves = 0

    def save(self, **fields):
        self.saves += 1
        raise RuntimeError("stop after counting")


def test_search_returns_text_and_unique_sources_without_storing():
    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        return httpx2.Response(200, json=provider_answer("Canberra."))

    answer = make_search(handler).search(QUERY)

    assert answer.text == "Canberra."
    assert [source.url for source in answer.sources] == [URL]
    assert bodies[0]["store"] is False
    assert bodies[0]["input"] == QUERY


def test_failures_are_not_retried_and_leak_nothing():
    calls = []
    lines = []
    error = {"error": {"message": f"bad key {SECRET} for {QUERY}"}}

    def handler(request):
        calls.append(request)
        return httpx2.Response(500, json=error)

    sink = logger.add(lines.append)
    try:
        with pytest.raises(WebSearchError) as raised:
            make_search(handler).search(QUERY)
    finally:
        logger.remove(sink)

    assert len(calls) == 1
    assert lines
    for text in [str(raised.value), *map(str, lines)]:
        assert SECRET not in text
        assert QUERY not in text


def test_timeout_and_empty_answer_are_explained():
    def time_out(request):
        raise httpx2.ReadTimeout("slow", request=request)

    def empty(request):
        return httpx2.Response(200, json=provider_answer(" "))

    with pytest.raises(WebSearchError, match="too long"):
        make_search(time_out).search(QUERY)
    with pytest.raises(WebSearchError, match="no answer"):
        make_search(empty).search(QUERY)


def test_tool_exists_only_with_web_search():
    without = MemoryAgent(None)
    names = [tool["name"] for tool in without.tool_definitions()]
    assert "web_search" not in names
    assert "web_search" not in without.instructions()

    agent = MemoryAgent(None, web=FakeWeb())
    names = [tool["name"] for tool in agent.tool_definitions()]
    assert "web_search" in names
    assert "web_search" in agent.instructions()

    arguments = json.dumps({"query": QUERY})
    result = json.loads(agent.run_tool("web_search", arguments))
    assert result["answer"] == "Canberra."
    assert result["sources"][0]["url"] == URL


def test_agent_reports_search_errors_and_rejects_long_queries():
    web = FakeWeb(WebSearchError("The web search took too long"))
    agent = MemoryAgent(None, web=web)

    failed = agent.run_tool("web_search", json.dumps({"query": QUERY}))
    assert "too long" in json.loads(failed)["error"]

    rejected = agent.run_tool("web_search", json.dumps({"query": "x" * 201}))
    assert "error" in json.loads(rejected)
    assert web.queries == [QUERY]


def test_web_search_is_off_by_default_and_needs_a_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("MNEMOSYNE_WEB_SEARCH", raising=False)
    settings = Settings(_env_file=None)
    assert settings.web_search is False
    assert build_web_search(settings) is None
    assert build_web_search(Settings(_env_file=None, web_search=True)) is None

    monkeypatch.setenv("OPENAI_API_KEY", SECRET)
    assert build_web_search(Settings(_env_file=None)) is None
    assert build_web_search(Settings(_env_file=None, web_search=True))


def request_tool(name, call_id, **arguments):
    call = SimpleNamespace(
        type="function_call",
        name=name,
        call_id=call_id,
        arguments=json.dumps(arguments),
    )
    response = SimpleNamespace(status="completed", output=[call])
    return SimpleNamespace(type="response.done", response=response)


def item_added(**fields):
    item = SimpleNamespace(**fields)
    return SimpleNamespace(type="conversation.item.added", item=item)


class FakeConnection:
    def __init__(self, events):
        self.events = events
        self.conversation = SimpleNamespace(item=self)
        self.response = self

    async def __aiter__(self):
        for event in self.events:
            yield event

    async def create(self, item=None):
        pass


@pytest.mark.asyncio
async def test_nothing_is_saved_after_a_search_until_the_user_speaks():
    search = request_tool("web_search", "web_1", query=QUERY)
    save = request_tool(
        "save_memory", "save_1", content="Cena", memory_type="fact"
    )
    speech = item_added(type="message", role="user")
    arrived = item_added(type="function_call_output", call_id="web_1")

    async def play(*events):
        memories, web = FakeMemories(), FakeWeb()
        agent = MemoryAgent(memories, web=web)
        voice = OpenAIRealtimeVoice(None, "test-model", agent)
        await voice._serve_tools(FakeConnection(events))
        return memories.saves, len(web.queries)

    assert await play(save) == (1, 0)
    assert await play(search, arrived, save, search) == (0, 1)
    assert await play(search, speech, arrived, save) == (0, 1)
    assert await play(search, arrived, speech, save) == (1, 1)
