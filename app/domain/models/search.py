from pydantic import AwareDatetime, BaseModel

from app.domain.models.memory import Memory, MemoryType


class MemoryFilter(BaseModel):
    memory_type: MemoryType | None = None
    date_from: AwareDatetime | None = None
    date_to: AwareDatetime | None = None
    tag: str | None = None


class SearchHit(BaseModel):
    memory: Memory
    score: float