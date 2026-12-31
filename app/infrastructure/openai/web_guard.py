from app.application.agent.memory_agent import WEB_SEARCH


class WebGuard:
    """Tracks if the user has spoken since web text entered the call."""

    def __init__(self) -> None:
        self.locked = False
        self._pending_call: str | None = None

    def tool_answered(self, name: str, call_id: str) -> None:
        if name == WEB_SEARCH:
            self.locked = True
            self._pending_call = call_id

    def item_added(self, item: object) -> None:
        kind = getattr(item, "type", None)

        if kind == "function_call_output":
            if getattr(item, "call_id", None) == self._pending_call:
                self._pending_call = None
            return

        # Speech from before the web text arrived must not unlock anything.
        is_user = kind == "message" and getattr(item, "role", None) == "user"
        if is_user and self._pending_call is None:
            self.locked = False
