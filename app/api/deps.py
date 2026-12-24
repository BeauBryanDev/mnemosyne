from typing import Annotated

from fastapi import Depends, Request

from app.application.usecases.memory_usecases import MemoryUseCases
from app.domain.models.errors import VoiceUnavailableError
from app.domain.ports.voice_gateway import VoiceGateway


def get_use_cases(request: Request) -> MemoryUseCases:
    return request.app.state.use_cases


def get_voice(request: Request) -> VoiceGateway:
    voice = request.app.state.voice
    if voice is None:
        raise VoiceUnavailableError("Set OPENAI_API_KEY in .env to use voice")
    return voice


UseCases = Annotated[MemoryUseCases, Depends(get_use_cases)]
Voice = Annotated[VoiceGateway, Depends(get_voice)]
