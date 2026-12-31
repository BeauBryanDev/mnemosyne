from typing import Protocol

from app.domain.models.web import WebAnswer


class WebSearch(Protocol):
    def search(self, query: str) -> WebAnswer: ...
