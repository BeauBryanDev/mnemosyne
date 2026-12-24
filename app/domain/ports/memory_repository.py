
from typing import Protocol
from uuid import UUID

from app.domain.models.memory import Memory
from app.domain.models.search import MemoryFilter, SearchHit, TagCount


class MemoryRepository(Protocol):
    def add(self, memory: Memory, embedding: list[float]) -> None: ...

    def get(self, memory_id: UUID) -> Memory | None: ...

    def list_recent(
        self, filters: MemoryFilter, limit: int, offset: int = 0
    ) -> list[Memory]: ...

    def list_all(self) -> list[Memory]: ...

    def list_tags(self, limit: int) -> list[TagCount]: ...

    def update(self, memory: Memory, embedding: list[float] | None) -> None: ...

    def delete(self, memory_id: UUID) -> bool: ...

    def search_by_vector(
        self, embedding: list[float], filters: MemoryFilter, limit: int
    ) -> list[SearchHit]: ...

    def search_by_text(
        self, query: str, filters: MemoryFilter, limit: int
    ) -> list[SearchHit]: ...
