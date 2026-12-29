from typing import Protocol

from app.domain.models.note import (
    FileStamp,
    Note,
    NoteInfo,
    SectionHit,
    SkippedNote,
    SkipReason,
)

#  NoteIndex is a typing.Protocol,

class NoteIndex(Protocol):
    def stamps(self) -> dict[str, FileStamp]: ...

    def put(
            self, note: Note, 
            stamp: FileStamp, 
            embeddings: list[list[float]]
            ) -> None: ...

    def skip(self, path: str, 
             stamp: FileStamp, 
             reason: SkipReason
             ) -> None: ...

    def remove(self, path: str) -> None: ...

    def list_notes(self) -> list[NoteInfo]: ...

    def list_skipped(self) -> list[SkippedNote]: ...

    def links_from(self, path: str) -> list[NoteInfo]: ...

    def links_to(self, path: str) -> list[NoteInfo]: ...

    def search_by_vector(
        self, embedding: list[float], 
        paths: list[str], 
        limit: int
    ) -> list[SectionHit]: ...

    def search_by_text(
        self, query: str, 
        paths: list[str], 
        limit: int
    ) -> list[SectionHit]: ...
