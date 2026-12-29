from typing import Protocol

from app.domain.models.note import FileStamp, Note


class NoteVault(Protocol):
    """Read-only on purpose: Mnemosyne never writes to the user's notes."""

    def scan(self) -> dict[str, FileStamp]: ...

    def read(self, path: str) -> Note: ...
