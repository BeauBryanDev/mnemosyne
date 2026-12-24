from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class VoiceCall:
    call_id: str
    answer_sdp: str


class VoiceGateway(Protocol):
    async def start_call(self, offer_sdp: str) -> VoiceCall: ...

    async def close(self) -> None: ...
