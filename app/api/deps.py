from typing import Annotated

from fastapi import Depends, Request

from app.application.usecases.memory_usecases import MemoryUseCases
from app.application.usecases.note_usecases import NoteUseCases
from app.domain.models.errors import NotesError, VoiceUnavailableError
from app.domain.ports.voice_gateway import VoiceGateway


def get_use_cases(request: Request) -> MemoryUseCases:
    return request.app.state.use_cases


def get_voice(request: Request) -> VoiceGateway:
    voice = request.app.state.voice
    if voice is None:
        raise VoiceUnavailableError("Set OPENAI_API_KEY in .env to use voice")
    return voice


def get_notes(request: Request) -> NoteUseCases:
    notes = request.app.state.notes
    if notes is None:
        raise NotesError("Set MNEMOSYNE_VAULT_DIR in .env to search your notes")
    return notes


UseCases = Annotated[MemoryUseCases, Depends(get_use_cases)]
Notes = Annotated[NoteUseCases, Depends(get_notes)]
Voice = Annotated[VoiceGateway, Depends(get_voice)]
