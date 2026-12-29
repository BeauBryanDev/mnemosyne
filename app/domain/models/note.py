from dataclasses import dataclass
from enum import StrEnum


@dataclass(frozen=True)
class FileStamp:
    """Changes whenever the file does, without having to read it."""

    modified_ns: int
    size: int


@dataclass(frozen=True)
class Section:
    heading: str
    text: str


@dataclass(frozen=True)
class NoteInfo:
    path: str
    title: str
    folder: str
    tags: tuple[str, ...]


@dataclass(frozen=True)
class Note:
    info: NoteInfo
    links: tuple[str, ...]
    sections: tuple[Section, ...]
    raw: str


@dataclass(frozen=True)
class SectionHit:
    section_id: int
    note: NoteInfo
    heading: str
    text: str
    score: float


@dataclass(frozen=True)
class NoteHit:
    note: NoteInfo
    heading: str
    text: str
    linked_notes: tuple[str, ...]


@dataclass(frozen=True)
class NoteSearch:
    hits: list[NoteHit]
    still_indexing: bool


@dataclass(frozen=True)
class Connections:
    note: NoteInfo
    links_to: list[NoteInfo]
    linked_from: list[NoteInfo]


class SkipReason(StrEnum):
    CREDENTIAL = "may contain a credential"
    TOO_LARGE = "too large"
    UNREADABLE = "could not be read"


@dataclass(frozen=True)
class SkippedNote:
    path: str
    reason: SkipReason


@dataclass(frozen=True)
class NoteStatus:
    indexed: int
    skipped: list[SkippedNote]
    indexing: bool
    problem: str | None
