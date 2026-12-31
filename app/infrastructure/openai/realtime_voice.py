import asyncio
from contextlib import suppress

from loguru import logger
from openai import (
    APIConnectionError,
    APIStatusError,
    AsyncOpenAI,
    AuthenticationError,
    OpenAIError,
    RateLimitError,
)
from openai.resources.realtime.realtime import AsyncRealtimeConnection
from websockets.exceptions import WebSocketException

from app.application.agent.memory_agent import MemoryAgent
from app.domain.models.errors import VoiceUnavailableError
from app.domain.ports.voice_gateway import VoiceCall
from app.infrastructure.openai.web_guard import WebGuard

VOICE = "cedar"
SIDEBAND_RETRY_DELAYS = (0.0, 0.5, 1.0, 2.0)


class OpenAIRealtimeVoice:
    """Audio flows between the browser and OpenAI; tools run here, over a
    second connection to the same call (the sideband)."""

    def __init__(self, client: AsyncOpenAI, 
                 model: str, 
                 agent: MemoryAgent
                 ) -> None:
        self._client = client
        self._model = model
        self._agent = agent
        self._calls: dict[str, asyncio.Task[None]] = {}

    async def start_call(self, offer_sdp: str) -> VoiceCall:
        try:
            answer = await self._client.realtime.calls.create(
                sdp=offer_sdp, 
                session=self._session()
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

        task = asyncio.create_task(self._attend(call_id))
        self._calls[call_id] = task
        task.add_done_callback(lambda _: self._calls.pop(call_id, None))
        logger.info("voice call started")
        
        return VoiceCall(call_id=call_id, answer_sdp=answer.text)

    async def close(self) -> None:
        calls = dict(self._calls)
        for task in calls.values():
            task.cancel()
            
        await asyncio.gather(*calls.values(), return_exceptions=True)
        await asyncio.gather(*(self._hang_up(call_id) for call_id in calls))


    async def _attend(self, call_id: str) -> None:
        try:
            connection = await self._connect(call_id)
            try:
                logger.info("voice tools connected")
                await self._serve_tools(connection)
            finally:
                await connection.close()
        except Exception as error:
            logger.warning("voice tools disconnected error={}", type(error).__name__)
        # A call without tools could only pretend to remember, so end it.
        await self._hang_up(call_id)


    async def _hang_up(self, call_id: str) -> None:
        with suppress(OpenAIError):
            await self._client.realtime.calls.hangup(call_id)
        logger.info("voice call ended")


    async def _connect(self, call_id: str) -> AsyncRealtimeConnection:
        # The call may take a moment to accept a second connection.
        for delay in SIDEBAND_RETRY_DELAYS:
            await asyncio.sleep(delay)
            try:
                return await self._client.realtime.connect(call_id=call_id).enter()
            except (OpenAIError, WebSocketException, OSError) as error:
                failure = error
        raise failure


    async def _serve_tools(self, connection: AsyncRealtimeConnection) -> None:
        guard = WebGuard()

        async for event in connection:
            if event.type == "error":
                logger.warning("voice provider error code={}", event.error.code)
            elif event.type == "response.done":
                await self._answer_tool_calls(
                    connection, event.response, guard
                )
            elif event.type == "conversation.item.added":
                guard.item_added(event.item)


    async def _answer_tool_calls(
        self, connection, response, guard: WebGuard
    ) -> None:
        # An interrupted response may hold a request the user cut short.
        if response.status != "completed":
            return
        requests = [i for i in response.output or [] if i.type == "function_call"]
        # Requests made together were written before any web text arrived.
        after_web = guard.locked
        for request in requests:
            output = await asyncio.to_thread(
                self._agent.run_tool,
                request.name,
                request.arguments,
                after_web,
            )
            guard.tool_answered(request.name, request.call_id)
            await connection.conversation.item.create(
                item={
                    "type": "function_call_output",
                    "call_id": request.call_id,
                    "output": output,
                }
            )
        if requests:
            await connection.response.create()


    def _session(self) -> dict:
        return {
            "type": "realtime",
            "model": self._model,
            "instructions": self._agent.instructions(),
            "tools": self._agent.tool_definitions(),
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
