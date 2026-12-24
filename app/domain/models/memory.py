from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


class MemoryType(StrEnum):
    THOUGHT = "thought"
    IDEA = "idea"
    EXPERIENCE = "experience"
    FACT = "fact"


class MemorySource(StrEnum):
    VOICE = "voice"
    TEXT = "text"


def utc_now() -> datetime:
    return datetime.now(UTC)


class Memory(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        validate_assignment=True,
    )

    id: UUID = Field(default_factory=uuid4)
    memory_type: MemoryType
    content: str = Field(min_length=1, max_length=10_000)
    transcript: str | None = None
    tags: list[str] = Field(default_factory=list)
    source: MemorySource = MemorySource.TEXT
    metadata: dict[str, Any] = Field(default_factory=dict)
    occurred_at: date | None = None
    schema_version: int = 2
    created_at: AwareDatetime = Field(default_factory=utc_now)
    updated_at: AwareDatetime = Field(default_factory=utc_now)

    @field_validator("tags")
    @classmethod
    def normalize_tags(cls, tags: list[str]) -> list[str]:
        cleaned = (tag.strip().lower() for tag in tags)
        return list(dict.fromkeys(tag for tag in cleaned if tag))
