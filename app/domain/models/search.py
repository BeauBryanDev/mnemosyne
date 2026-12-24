from datetime import date

from pydantic import BaseModel, field_validator

from app.domain.models.memory import Memory, MemoryType


class MemoryFilter(BaseModel):
    memory_type: MemoryType | None = None
    date_from: date | None = None
    date_to: date | None = None
    tag: str | None = None
    
    
    @field_validator("tag")
    @classmethod
    def normalize_tag(cls, v: str | None) -> str | None:
        if v is not None:
            return v.strip().lower()
        return v 


class SearchHit(BaseModel):
    memory: Memory
    score: float


class TagCount(BaseModel):
    tag: str
    count: int
