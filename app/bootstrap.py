
from app.application.usecases.memory_usecases import MemoryUseCases
from app.core.config import Settings
from app.core.logging import setup_logging
from app.domain.ports.embedding_provider import EmbeddingProvider
from app.domain.ports.voice_gateway import VoiceGateway
from app.infrastructure.database.sqlite_memory_repository import (
    SqliteMemoryRepository,
)


def build_embeddings(settings: Settings) -> EmbeddingProvider:
    if settings.embedding_backend == "openai":
        from app.infrastructure.openai.embedding_provider import (
            OpenAIEmbeddingProvider,
        )

        return OpenAIEmbeddingProvider(settings.openai_api_key.get_secret_value())

    from app.infrastructure.embeddings.fastembed_provider import FastEmbedProvider

    return FastEmbedProvider(settings.models_dir)


def build_use_cases(settings: Settings) -> MemoryUseCases:
    # Created before the log sink so the directory is private from the start.
    settings.data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    setup_logging(settings.log_level, settings.log_dir)

    embeddings = build_embeddings(settings)
    repository = SqliteMemoryRepository(
        settings.db_path, 
        embeddings.model_name, 
        embeddings.dimensions
    )
    return MemoryUseCases(repository, embeddings)


def build_voice(
    settings: Settings, use_cases: MemoryUseCases
) -> VoiceGateway | None:
    if settings.openai_api_key is None:
        return None

    from openai import AsyncOpenAI

    from app.application.agent.memory_agent import MemoryAgent
    from app.infrastructure.openai.realtime_voice import OpenAIRealtimeVoice

    client = AsyncOpenAI(api_key=settings.openai_api_key.get_secret_value())
    return OpenAIRealtimeVoice(
        client, settings.realtime_model, MemoryAgent(use_cases)
    )
