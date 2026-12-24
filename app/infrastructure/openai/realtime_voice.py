from loguru import logger
from openai import (
    APIConnectionError,
    APIStatusError,
    AsyncOpenAI,
    AuthenticationError,
    RateLimitError,
)

from app.domain.models.errors import VoiceUnavailableError
from app.domain.ports.voice_gateway import VoiceCall

VOICE = "cedar"

INSTRUCTIONS = """\
You are Mnemosyne, a calm and thoughtful memory companion.
Speak the user's language and keep answers to one or two sentences.
You cannot save or search memories yet. If asked, say so; never pretend you did.
"""


class OpenAIRealtimeVoice:
    def __init__(self, client: AsyncOpenAI, model: str) -> None:
        self._client = client
        self._model = model

    async def start_call(self, offer_sdp: str) -> VoiceCall:
        try:
            answer = await self._client.realtime.calls.create(
                sdp=offer_sdp, session=self._session()
            )
        except (APIConnectionError, APIStatusError) as error:
            # The provider's message can contain part of the API key.
            logger.error(
                "voice call failed error={} status={}",
                type(error).__name__,
                getattr(error, "status_code", None),
            )
            raise VoiceUnavailableError(self._explain(error)) from None

        location = answer.response.headers.get("location", "")
        call_id = location.rstrip("/").rsplit("/", 1)[-1]
        if not call_id:
            raise VoiceUnavailableError("OpenAI did not return a call id")
        logger.info("voice call started")
        return VoiceCall(call_id=call_id, answer_sdp=answer.text)

    def _session(self) -> dict:
        return {
            "type": "realtime",
            "model": self._model,
            "instructions": INSTRUCTIONS,
            "audio": {
                # Waits for the end of a thought instead of any short pause.
                "input": {"turn_detection": {"type": "semantic_vad"}},
                "output": {"voice": VOICE},
            },
        }

    @staticmethod
    def _explain(error: APIConnectionError | APIStatusError) -> str:
        if isinstance(error, AuthenticationError):
            return "OpenAI rejected the API key"
        if isinstance(error, RateLimitError):
            return "OpenAI quota or rate limit reached; check your billing"
        if isinstance(error, APIConnectionError):
            return "Could not reach OpenAI"
        return f"OpenAI refused the call (HTTP {error.status_code})"
