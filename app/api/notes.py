from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import Notes
from app.application.usecases.note_usecases import MAX_NOTE_LIMIT
from app.domain.models.note import NoteSearch, NoteStatus

router = APIRouter(prefix="/notes", tags=["notes"])


class NoteQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: Annotated[str, Field(min_length=1, max_length=1_000)]
    folder: str | None = None
    tag: str | None = None
    limit: Annotated[int, Field(ge=1, le=MAX_NOTE_LIMIT)] = 5


# POST keeps the query out of URLs, browser history and access logs.
@router.post("/search")
def search_notes(body: NoteQuery, notes: Notes) -> NoteSearch:
    return notes.search(body.query, body.folder, body.tag, body.limit)


@router.get("/status")
def notes_status(notes: Notes) -> NoteStatus:
    return notes.status()
