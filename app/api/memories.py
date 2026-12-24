from datetime import date
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Query, Response, status
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from app.api.deps import UseCases
from app.application.usecases.memory_usecases import MAX_LIMIT
from app.domain.models.memory import Memory, MemoryType, utc_now
from app.domain.models.search import MemoryFilter, SearchHit, TagCount

Content = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10_000)
]
Limit = Annotated[int, Field(ge=1, le=MAX_LIMIT)]
Offset = Annotated[int, Field(ge=0)]

router = APIRouter(tags=["memories"])


class MemoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: Content
    memory_type: MemoryType
    tags: list[str] = []
    metadata: dict[str, Any] = {}
    occurred_at: date | None = None


class MemoryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: Content | None = None
    memory_type: MemoryType | None = None
    tags: list[str] | None = None
    metadata: dict[str, Any] | None = None
    occurred_at: date | None = None


class MemorySearch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: Content
    filters: MemoryFilter = MemoryFilter()
    limit: Limit = 5


class MemoryPage(MemoryFilter):
    limit: Limit = 20
    offset: Offset = 0


class MemoryExport(BaseModel):
    format_version: int = 1
    exported_at: AwareDatetime
    memories: list[Memory]


@router.post("/memories", status_code=status.HTTP_201_CREATED)
def create_memory(body: MemoryCreate, use_cases: UseCases) -> Memory:
    return use_cases.save(**body.model_dump())


@router.get("/memories")
def list_memories(
    page: Annotated[MemoryPage, Query()], use_cases: UseCases
) -> list[Memory]:
    return use_cases.list_recent(page, page.limit, page.offset)


# POST keeps the query out of URLs, browser history and access logs.
@router.post("/memories/search")
def search_memories(body: MemorySearch, use_cases: UseCases) -> list[SearchHit]:
    return use_cases.search(body.query, body.filters, body.limit)


@router.get("/memories/{memory_id}")
def get_memory(memory_id: UUID, use_cases: UseCases) -> Memory:
    return use_cases.get(memory_id)


@router.patch("/memories/{memory_id}")
def update_memory(memory_id: UUID, body: MemoryUpdate, use_cases: UseCases) -> Memory:
    # An explicit null removes the date; leaving the field out keeps it.
    clear_date = "occurred_at" in body.model_fields_set and body.occurred_at is None
    return use_cases.update(
        memory_id, **body.model_dump(), clear_occurred_at=clear_date
    )


@router.delete("/memories/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory(memory_id: UUID, use_cases: UseCases) -> None:
    use_cases.delete(memory_id)


@router.get("/tags")
def list_tags(use_cases: UseCases) -> list[TagCount]:
    return use_cases.list_tags()


@router.get("/export")
def export_memories(response: Response, use_cases: UseCases) -> MemoryExport:
    filename = f"mnemosyne-{date.today().isoformat()}.json"
    response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.headers["Cache-Control"] = "no-store"
    return MemoryExport(exported_at=utc_now(), memories=use_cases.export())
