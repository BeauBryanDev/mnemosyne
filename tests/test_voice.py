import json
from datetime import date
from types import SimpleNamespace

import httpx2
import pytest
from fastapi.testclient import TestClient
from openai import AsyncOpenAI

from app.application.agent.memory_agent import MemoryAgent
from app.application.usecases.memory_usecases import MemoryUseCases
from app.domain.models.errors import VoiceUnavailableError
from app.infrastructure.database.sqlite_memory_repository import SqliteMemoryRepository
from app.infrastructure.openai.realtime_voice import OpenAIRealtimeVoice
from app.main import create_app

SECRET = "sk-test-secret"


def make_voice(handler):
    client = AsyncOpenAI(
        api_key=SECRET,
        max_retries=0,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)),
    )
    return OpenAIRealtimeVoice(client, "test-model", MemoryAgent(None))


def make_client(voice):
    # Voice routes never touch the memories, so no repository is needed here.
    app = create_app(MemoryUseCases(None, None), voice)
    return TestClient(app, base_url="http://127.0.0.1:8000")


@pytest.mark.asyncio
async def test_start_call_sends_offer_and_reads_call_id():
    requests = []

    def handler(request):
        requests.append(request)
        return httpx2.Response(
            201,
            text="v=0 answer",
            headers={"Location": "/v1/realtime/calls/rtc_123"},
        )

    voice = make_voice(handler)
    call = await voice.start_call("v=0 offer")
    await voice.close()

    assert (call.call_id, call.answer_sdp) == ("rtc_123", "v=0 answer")
    body = requests[0].content.decode()
    assert requests[0].url.path == "/v1/realtime/calls"
    assert "v=0 offer" in body
    assert "test-model" in body
    assert "save_memory" in body
    assert requests[-1].url.path == "/v1/realtime/calls/rtc_123/hangup"


@pytest.mark.asyncio
async def test_missing_call_id_is_an_error():
    voice = make_voice(lambda request: httpx2.Response(201, text="v=0"))
    with pytest.raises(VoiceUnavailableError):
        await voice.start_call("v=0 offer")


@pytest.mark.parametrize("code, expected", [(401, "API key"), (429, "quota")])
def test_provider_errors_are_clear_and_never_leak_the_key(code, expected):
    error = {"error": {"message": f"Incorrect API key provided: {SECRET}"}}
    voice = make_voice(lambda request: httpx2.Response(code, json=error))
    with make_client(voice) as client:
        response = client.post("/api/voice/calls", json={"sdp": "v=0 offer"})
    assert response.status_code == 503
    assert expected in response.json()["detail"]
    assert SECRET not in response.text


def test_voice_without_api_key_explains_what_to_do():
    with make_client(None) as client:
        response = client.post("/api/voice/calls", json={"sdp": "v=0 offer"})
        assert response.status_code == 503
        assert "OPENAI_API_KEY" in response.json()["detail"]
        assert client.get("/api/voice/test").status_code == 200


class FakeEmbeddings:
    model_name = "fake"
    dimensions = 3

    def embed_document(self, text):
        return [1.0, 0.0, 0.0]

    def embed_query(self, text):
        return [1.0, 0.0, 0.0]


@pytest.fixture
def use_cases(tmp_path):
    repository = SqliteMemoryRepository(tmp_path / "test.db", "fake", 3)
    return MemoryUseCases(repository, FakeEmbeddings())


@pytest.fixture
def agent(use_cases):
    return MemoryAgent(use_cases)


def run(agent, name, **arguments):
    return json.loads(agent.run_tool(name, json.dumps(arguments)))


def test_agent_saves_by_voice_and_recalls_by_event_date(agent, use_cases):
    run(
        agent,
        "save_memory",
        content="Cena en Barichara",
        memory_type="experience",
        occurred_at="2026-12-20",
    )
    assert use_cases.list_recent()[0].source == "voice"

    day = {"date_from": "2026-12-20", "date_to": "2026-12-20"}
    listed = run(agent, "list_memories", **day)["memories"]
    found = run(agent, "search_memories", query="cena", tag="", **day)["memories"]
    assert listed[0]["content"] == found[0]["content"] == "Cena en Barichara"
    assert found[0]["occurred_at"] == "2026-12-20"


def test_agent_reports_bad_requests_without_saving(agent, use_cases):
    assert "error" in run(agent, "delete_memory", memory_id="1")
    assert "error" in run(agent, "save_memory", content="x", memory_type="secret")
    assert "error" in json.loads(agent.run_tool("save_memory", "{broken"))
    assert use_cases.list_recent() == []


def test_agent_can_only_propose_a_deletion(agent, use_cases):
    memory = use_cases.save("Cena en Barichara", "experience")
    found = run(agent, "search_memories", query="cena")["memories"]
    assert found[0]["id"] == str(memory.id)

    proposal = run(agent, "propose_deletion", memory_id=found[0]["id"])
    assert proposal["memory"]["content"] == "Cena en Barichara"
    assert use_cases.get(memory.id) == memory
    assert not [
        tool for tool in agent.tool_definitions() if tool["name"].startswith("delete")
    ]

    use_cases.delete(memory.id)
    assert "error" in run(agent, "propose_deletion", memory_id=found[0]["id"])


def test_agent_definitions_are_flat_and_prompt_knows_today(agent):
    definitions = json.dumps(agent.tool_definitions())
    assert "$ref" not in definitions
    assert "anyOf" not in definitions
    assert '"enum": ["thought", "idea", "experience", "fact"]' in definitions
    assert date.today().isoformat() in agent.instructions()


class FakeConnection:
    def __init__(self, events):
        self.events = events
        self.sent = []
        self.conversation = SimpleNamespace(
            item=SimpleNamespace(create=self._create_item)
        )
        self.response = SimpleNamespace(create=self._create_response)

    async def __aiter__(self):
        for event in self.events:
            yield event

    async def _create_item(self, item):
        self.sent.append(item)

    async def _create_response(self):
        self.sent.append("response.create")


def tool_request(status):
    call = SimpleNamespace(
        type="function_call",
        name="save_memory",
        call_id="call_1",
        arguments='{"content": "Cena", "memory_type": "experience"}',
    )
    response = SimpleNamespace(status=status, output=[call])
    return SimpleNamespace(type="response.done", response=response)


@pytest.mark.asyncio
async def test_sideband_runs_only_completed_requests(agent, use_cases):
    voice = OpenAIRealtimeVoice(None, "test-model", agent)

    interrupted = FakeConnection([tool_request("cancelled")])
    await voice._serve_tools(interrupted)
    assert interrupted.sent == []
    assert use_cases.list_recent() == []

    completed = FakeConnection([tool_request("completed")])
    await voice._serve_tools(completed)
    output, follow_up = completed.sent
    assert output["call_id"] == "call_1"
    assert "saved" in json.loads(output["output"])
    assert follow_up == "response.create"
    assert len(use_cases.list_recent()) == 1
