import httpx2
import pytest
from fastapi.testclient import TestClient
from openai import AsyncOpenAI

from app.application.usecases.memory_usecases import MemoryUseCases
from app.domain.models.errors import VoiceUnavailableError
from app.infrastructure.openai.realtime_voice import OpenAIRealtimeVoice
from app.main import create_app

SECRET = "sk-test-secret"


def make_voice(handler):
    client = AsyncOpenAI(
        api_key=SECRET,
        max_retries=0,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)),
    )
    return OpenAIRealtimeVoice(client, "test-model")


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

    call = await make_voice(handler).start_call("v=0 offer")

    assert (call.call_id, call.answer_sdp) == ("rtc_123", "v=0 answer")
    body = requests[0].content.decode()
    assert requests[0].url.path == "/v1/realtime/calls"
    assert "v=0 offer" in body
    assert "test-model" in body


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
