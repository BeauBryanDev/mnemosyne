
from datetime import date
from typing import Any
from uuid import UUID

from loguru import logger

from app.application.services.keywords import extract_keywords
from app.application.services.rank_fusion import reciprocal_rank_fusion
from app.domain.models.errors import MemoryNotFoundError
from app.domain.models.memory import Memory, MemorySource, MemoryType, utc_now
from app.domain.models.search import MemoryFilter, SearchHit, TagCount
from app.domain.ports.embedding_provider import EmbeddingProvider
from app.domain.ports.memory_repository import MemoryRepository

MAX_LIMIT = 50


class MemoryUseCases:
    def __init__(
        self,
        repository: MemoryRepository,
        embeddings: EmbeddingProvider,
        min_similarity: float = 0.25,
    ) -> None:
        self._repository = repository
        self._embeddings = embeddings
        self._min_similarity = min_similarity

    def save(
        self,
        content: str,
        memory_type: MemoryType,
        tags: list[str] | None = None,
        source: MemorySource = MemorySource.TEXT,
        transcript: str | None = None,
        metadata: dict[str, Any] | None = None,
        occurred_at: date | None = None,
    ) -> Memory:
        memory = Memory(
            content=content,
            memory_type=memory_type,
            tags=tags or [],
            source=source,
            transcript=transcript,
            metadata=metadata or {},
            occurred_at=occurred_at,
        )
        self._repository.add(memory, self._embeddings.embed_document(memory.content))
        logger.info("memory saved id={}", memory.id)
        return memory


    def get(self, memory_id: UUID) -> Memory:
        memory = self._repository.get(memory_id)
        if memory is None:
            raise MemoryNotFoundError(memory_id)
        return memory


    def list_recent(
        self, filters: MemoryFilter | None = None, 
        limit: int = 10,
        offset: int = 0,
    ) -> list[Memory]:
        return self._repository.list_recent(
            filters or MemoryFilter(), self._clamp(limit), max(0, offset)
        )


    def export(self) -> list[Memory]:
        memories = self._repository.list_all()
        logger.info("memories exported count={}", len(memories))
        return memories


    def list_tags(self, limit: int = MAX_LIMIT) -> list[TagCount]:
        return self._repository.list_tags(self._clamp(limit))


    def search(
        self, query: str, 
        filters: MemoryFilter | None = None, 
        limit: int = 5
    ) -> list[SearchHit]:
        if not query.strip():
            return []
        filters = filters or MemoryFilter()
        limit = self._clamp(limit)
        candidates = limit * 4

        by_meaning = [
            hit
            for hit in self._repository.search_by_vector(
                self._embeddings.embed_query(query), 
                filters, 
                candidates
            )
            if hit.score >= self._min_similarity
        ]
        keywords = extract_keywords(query)
        by_words = (
            self._repository.search_by_text(keywords, filters, candidates)
            if keywords
            else []
        )
        results = reciprocal_rank_fusion([by_meaning, by_words], limit)
        logger.info("memory search results={}", len(results))
        return results


    def update(
        self,
        memory_id: UUID,
        content: str | None = None,
        memory_type: MemoryType | None = None,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        occurred_at: date | None = None,
        clear_occurred_at: bool = False,
    ) -> Memory:
        current = self.get(memory_id)
        changes = {
            "content": content,
            "memory_type": memory_type,
            "tags": tags,
            "metadata": metadata,
            "occurred_at": occurred_at,
        }
        changes = {key: value for key, value in changes.items() if value is not None}
        if clear_occurred_at:
            changes["occurred_at"] = None
        if not changes:
            return current

        updated = Memory.model_validate(
            {**current.model_dump(), **changes, "updated_at": utc_now()}
        )
        embedding = (
            self._embeddings.embed_document(updated.content)
            if updated.content != current.content
            else None
        )
        self._repository.update(updated, embedding)
        logger.info("memory updated id={}", memory_id)
        return updated


    def delete(self, memory_id: UUID) -> None:
        if not self._repository.delete(memory_id):
            raise MemoryNotFoundError(memory_id)
        logger.info("memory deleted id={}", memory_id)


    @staticmethod
    def _clamp(limit: int) -> int:
        return max(1, min(limit, MAX_LIMIT))