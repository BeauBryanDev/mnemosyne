from datetime import date
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.models.memory import MemoryType
from app.domain.models.search import MemoryFilter

MAX_RESULTS = 10


class ToolArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @model_validator(mode="before")
    @classmethod
    def drop_empty_values(cls, data: Any) -> Any:
        # Models often send "" or null for optional fields they do not use.
        if isinstance(data, dict):
            return {
                key: value
                for key, value in data.items()
                if value not in ("", None)
            }
        return data


class SaveArguments(ToolArguments):
    content: str = Field(
        min_length=1,
        max_length=10_000,
        description="The memory, in the user's words"
    )
    memory_type: MemoryType
    tags: list[str] = Field(default=[], description="Up to three short topics")
    occurred_at: date | None = Field(
        default=None,
        description="Day it happened, YYYY-MM-DD, only if the user said it"
    )


class ListArguments(ToolArguments):
    memory_type: MemoryType | None = None
    tag: str | None = None
    date_from: date | None = Field(
        default=None,
        description="First day, YYYY-MM-DD, inclusive"
    )
    date_to: date | None = Field(
        default=None,
        description="Last day, YYYY-MM-DD, inclusive"
    )
    limit: int = Field(default=5, ge=1, le=MAX_RESULTS)

    def filters(self) -> MemoryFilter:
        fields = set(MemoryFilter.model_fields)
        return MemoryFilter(**self.model_dump(include=fields))


class SearchArguments(ListArguments):
    query: str = Field(min_length=1, description="What to look for, by meaning")


class ProposeDeletionArguments(ToolArguments):
    memory_id: UUID = Field(description="The id returned by search or list")


class SearchNotesArguments(ToolArguments):
    query: str = Field(min_length=1, description="What to look for, by meaning")
    folder: str | None = Field(
        default=None, description="Only if the user names a folder"
    )
    tag: str | None = Field(
        default=None, description="Only if the user names a tag"
    )
    limit: int = Field(default=4, ge=1, le=MAX_RESULTS)


class NoteConnectionsArguments(ToolArguments):
    title: str = Field(min_length=1, description="The title of the note")


class WebSearchArguments(ToolArguments):
    query: str = Field(
        min_length=1,
        max_length=200,
        description="A public question, with no private details of the user",
    )
