import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID

from loguru import logger
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.application.agent.prompt import build_prompt
from app.application.usecases.memory_usecases import MemoryUseCases
from app.domain.models.errors import MemoryNotFoundError
from app.domain.models.memory import Memory, MemorySource, MemoryType
from app.domain.models.search import MemoryFilter

MAX_RESULTS = 10


class ToolArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @model_validator(mode="before")
    @classmethod
    def drop_empty_values(cls, data: Any) -> Any:
        # Models often send "" or null for optional fields they do not use.
        if isinstance(data, dict):
            return {key: value for key, value in data.items() if value not in ("", None)}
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
        return MemoryFilter(**self.model_dump(include=set(MemoryFilter.model_fields)))


class SearchArguments(ListArguments):
    query: str = Field(min_length=1, description="What to look for, by meaning")


class ProposeDeletionArguments(ToolArguments):
    memory_id: UUID = Field(description="The id returned by search or list")


@dataclass(frozen=True)
class Tool:
    description: str
    arguments: type[ToolArguments]
    run: Callable[[Any], dict[str, Any]]


class MemoryAgent:
    """The voice agent: its prompt and the tools it may use."""

    def __init__(self, use_cases: MemoryUseCases) -> None:
        self._use_cases = use_cases
        self._tools = {
            "save_memory": Tool(
                "Store a new memory. Use only when the user explicitly asks.",
                SaveArguments,
                self._save,
            ),
            "search_memories": Tool(
                "Find memories by meaning and keywords, most relevant first.",
                SearchArguments,
                self._search,
            ),
            "list_memories": Tool(
                "List memories, most recently saved first. Use it for questions "
                "about a day or period without a specific topic.",
                ListArguments,
                self._list,
            ),
            "propose_deletion": Tool(
                "Show the user a card with one memory and a Delete button. It "
                "deletes nothing: only the user can, by pressing the button.",
                ProposeDeletionArguments,
                self._propose_deletion,
            ),
        }

    def instructions(self) -> str:
        return build_prompt(date.today())


    def tool_definitions(self) -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "name": name,
                "description": tool.description,
                "parameters": _flat_schema(tool.arguments),
            }
            for name, tool in self._tools.items()
        ]


    def run_tool(self, name: str, arguments: str) -> str:
        """Run a tool and return JSON. Failures are reported, never raised."""
        tool = self._tools.get(name)
        
        if tool is None:
            return _to_json({"error": "Unknown tool"})
        
        try:
            result = tool.run(tool.arguments.model_validate(json.loads(arguments)))
            
        except json.JSONDecodeError:
            return _to_json({"error": "Arguments are not valid JSON"})
        
        except ValidationError as error:
            problems = [
                f"{'.'.join(map(str, issue['loc']))}: {issue['msg']}"
                for issue in error.errors()
            ]
            return _to_json({"error": "Invalid arguments", "problems": problems})
        
        except MemoryNotFoundError:
            return _to_json({"error": "That memory does not exist"})
        
        except Exception as error:
            logger.error("tool failed name={} error={}", name, type(error).__name__)
            return _to_json({"error": "The tool failed; nothing was confirmed"})
        
        logger.info("tool completed name={}", name)
        
        return _to_json(result)


    def _save(self, arguments: SaveArguments) -> dict[str, Any]:
        memory = self._use_cases.save(
            **arguments.model_dump(),
            source=MemorySource.VOICE
        )
        return {"saved": _to_view(memory)}


    def _search(self, arguments: SearchArguments) -> dict[str, Any]:
        hits = self._use_cases.search(
            arguments.query, 
            arguments.filters(), 
            arguments.limit
        )
        return {"memories": [_to_view(hit.memory) for hit in hits]}

    def _list(self, arguments: ListArguments) -> dict[str, Any]:
        memories = self._use_cases.list_recent(arguments.filters(), arguments.limit)
        
        return {"memories": [_to_view(memory) for memory in memories]}


    def _propose_deletion(self, arguments: ProposeDeletionArguments) -> dict[str, Any]:
        memory = self._use_cases.get(arguments.memory_id)
        return {"status": "card shown, not deleted", "memory": _to_view(memory)}


def _to_view(memory: Memory) -> dict[str, Any]:
    return {
        "id": memory.id,
        "content": memory.content,
        "memory_type": memory.memory_type,
        "tags": memory.tags,
        "occurred_at": memory.occurred_at,
        "saved_on": memory.created_at.astimezone().date(),
    }


def _to_json(value: dict[str, Any]) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def _flat_schema(model: type[BaseModel]) -> dict[str, Any]:
    """JSON Schema without $ref or null unions, which voice models follow better."""
    schema = model.model_json_schema()
    definitions = schema.pop("$defs", {})
    
    for name, field in schema["properties"].items():
        options = [o for o in field.pop("anyOf", []) if o.get("type") != "null"]
        field |= options[0] if options else {}
        
        if "$ref" in field:
            field |= definitions[field.pop("$ref").rsplit("/", 1)[-1]]
            
        if field.get("default") is None:
            field.pop("default", None)
        field.pop("title", None)
        
    schema.pop("title", None)
    
    return schema
