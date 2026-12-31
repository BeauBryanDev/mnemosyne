"""Composition root shared by the MCP server and the web app."""

from dataclasses import dataclass

from app.application.usecases.memory_usecases import MemoryUseCases
from app.application.usecases.note_usecases import NoteUseCases
from app.core.config import Settings
from app.core.logging import setup_logging
from app.domain.ports.embedding_provider import EmbeddingProvider
from app.domain.ports.voice_gateway import VoiceGateway
from app.domain.ports.web_search import WebSearch
from app.infrastructure.database.sqlite_memory_repository import (
    SqliteMemoryRepository,
)


@dataclass(frozen=True)
class Core:
    """What every gate shares. There are no notes without a configured vault."""

    memories: MemoryUseCases
    notes: NoteUseCases | None = None
    embeddings: EmbeddingProvider | None = None


def build_embeddings(settings: Settings) -> EmbeddingProvider:
    if settings.embedding_backend == "openai":
        from app.infrastructure.openai.embedding_provider import (
            OpenAIEmbeddingProvider,
        )

        return OpenAIEmbeddingProvider(settings.openai_api_key.get_secret_value())

    from app.infrastructure.embeddings.fastembed_provider import FastEmbedProvider

    return FastEmbedProvider(settings.models_dir)


def build_core(settings: Settings) -> Core:
    # Created before the log sink so the directory is private from the start.
    settings.data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    setup_logging(settings.log_level, settings.log_dir)

    embeddings = build_embeddings(settings)
    repository = SqliteMemoryRepository(
        settings.db_path, embeddings.model_name, embeddings.dimensions
    )
    return Core(
        memories=MemoryUseCases(repository, embeddings),
        notes=build_notes(settings, embeddings),
        embeddings=embeddings,
    )


def build_notes(
    settings: Settings, embeddings: EmbeddingProvider, min_similarity: float = 0.25
) -> NoteUseCases | None:
    if settings.vault_dir is None:
        return None

    from app.infrastructure.database.sqlite_note_index import SqliteNoteIndex
    from app.infrastructure.obsidian.vault import ObsidianVault

    source = f"{settings.vault_dir}:{embeddings.model_name}:{embeddings.dimensions}"
    notes = NoteUseCases(
        ObsidianVault(settings.vault_dir),
        SqliteNoteIndex(settings.notes_db_path, source),
        embeddings,
        min_similarity,
    )
    notes.start_sync()
    return notes


def build_web_search(settings: Settings) -> WebSearch | None:
    if not settings.web_search or settings.openai_api_key is None:
        return None

    from openai import OpenAI

    from app.infrastructure.openai.web_search import OpenAIWebSearch

    key = settings.openai_api_key.get_secret_value()
    return OpenAIWebSearch(OpenAI(api_key=key))


def build_voice(settings: Settings, core: Core) -> VoiceGateway | None:
    if settings.openai_api_key is None:
        return None

    from openai import AsyncOpenAI

    from app.application.agent.memory_agent import MemoryAgent
    from app.infrastructure.openai.realtime_voice import OpenAIRealtimeVoice

    client = AsyncOpenAI(api_key=settings.openai_api_key.get_secret_value())
    agent = MemoryAgent(core.memories, core.notes, build_web_search(settings))
    return OpenAIRealtimeVoice(client, settings.realtime_model, agent)
