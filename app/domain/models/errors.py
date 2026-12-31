
from uuid import UUID


class MemoryNotFoundError(Exception):
    def __init__(self, memory_id: UUID) -> None:
        super().__init__(f"Memory {memory_id} does not exist")
        self.memory_id = memory_id


class VoiceUnavailableError(Exception):
    """The voice call could not start; the message is safe to show to the user."""


class NotesError(Exception):
    """A problem with the notes; the message is safe to show to the user."""


class WebSearchError(Exception):
    """A failed web search; the message is safe to show to the user."""
