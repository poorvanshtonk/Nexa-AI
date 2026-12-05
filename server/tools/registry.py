"""Tool schema registry.

This is the seam where capabilities plug into the Jarvis core. Native Ollama
tools and future MCP-discovered tools share one callable interface, so adding
an MCP adapter only requires calling register_tool() at startup.
"""

from __future__ import annotations

import inspect
import logging
from dataclasses import dataclass
from typing import Any, Callable

from tools.datetime_tool import get_current_datetime
from tools.search_tool import search_web
from tools.weather_tool import fetch_weather

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    display_name: str
    category: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[..., str]

    def to_schema(self) -> dict[str, Any]:
        """OpenAI/Ollama compatible function-calling schema."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


@dataclass
class ToolResult:
    name: str
    arguments: dict[str, Any]
    output: str
    status: str = "succeeded"  # succeeded | failed


_REGISTRY: dict[str, ToolDefinition] = {}


def register_tool(definition: ToolDefinition) -> None:
    """Register (or replace) a tool. MCP adapters call this at startup."""
    if not definition.name or not definition.name.strip():
        raise ValueError("Tool name cannot be empty")
    _REGISTRY[definition.name.strip()] = definition


def get_tool(name: str) -> ToolDefinition | None:
    return _REGISTRY.get(name)


def all_tools() -> list[ToolDefinition]:
    return list(_REGISTRY.values())


def get_tool_schemas() -> list[dict[str, Any]]:
    return [definition.to_schema() for definition in _REGISTRY.values()]


def _coerce_argument(value: Any, schema: dict[str, Any]) -> Any:
    """Coerce common LLM argument types without rejecting harmless extras."""
    kind = schema.get("type")
    if kind == "integer":
        try:
            return int(value)
        except (TypeError, ValueError):
            return None
    if kind == "number":
        try:
            return float(value)
        except (TypeError, ValueError):
            return None
    if kind == "boolean":
        if isinstance(value, str):
            return value.strip().lower() in {"true", "1", "yes"}
        return bool(value)
    if kind == "string" and not isinstance(value, str):
        return str(value)
    return value


def execute_tool(
    name: str,
    arguments: dict[str, Any] | None = None,
    context: dict[str, Any] | None = None,
) -> ToolResult:
    """Execute a registered tool with structured arguments.

    Unknown arguments are ignored (models sometimes add extras); missing
    required arguments and bad types are reported back to the model so it can
    recover on the next turn. Handlers that declare a ``context`` parameter
    receive user context (e.g. the detected city) automatically.
    """
    raw_args = arguments if isinstance(arguments, dict) else {}
    definition = get_tool(name)
    if definition is None:
        return ToolResult(
            name=name,
            arguments=raw_args,
            output=f"Unknown tool: {name}",
            status="failed",
        )

    properties = definition.parameters.get("properties", {})
    required = definition.parameters.get("required", [])
    call_args: dict[str, Any] = {}
    for key, value in raw_args.items():
        if key in properties:
            coerced = _coerce_argument(value, properties[key])
            if coerced is not None:
                call_args[key] = coerced

    missing = [key for key in required if key not in call_args or call_args[key] == ""]
    if missing:
        return ToolResult(
            name=name,
            arguments=raw_args,
            output=f"Missing required argument(s): {', '.join(missing)}.",
            status="failed",
        )

    try:
        handler_kwargs = dict(call_args)
        try:
            accepts_context = "context" in inspect.signature(definition.handler).parameters
        except (TypeError, ValueError):
            accepts_context = False
        if accepts_context:
            handler_kwargs["context"] = context or {}

        output = definition.handler(**handler_kwargs)
        if output is None:
            output = ""
        if not isinstance(output, str):
            output = str(output)
        return ToolResult(name=name, arguments=raw_args, output=output, status="succeeded")
    except Exception as exc:  # noqa: BLE001 - tool errors must reach the model
        logger.exception("Tool %s execution failed", name)
        return ToolResult(
            name=name,
            arguments=raw_args,
            output=f"Tool error while running {name}: {exc}",
            status="failed",
        )


# Built-in capabilities. The MCP layer can add more via register_tool().
def _weather_tool(city: str | None = None, context: dict[str, Any] | None = None) -> str:
    """Use an explicit city, otherwise the user's saved location."""
    selected = (city or "").strip() or str((context or {}).get("city") or "").strip()
    if not selected:
        return (
            "I don't have a location saved for you yet. Ask Nexa to detect your "
            "location, or tell me which city you mean."
        )
    return fetch_weather(selected)


register_tool(
    ToolDefinition(
        name="get_datetime",
        display_name="Date & Time",
        category="system",
        description=(
            "Get the current date, weekday, and local time. Use this for any "
            "question about today's date or the current time."
        ),
        parameters={"type": "object", "properties": {}, "required": []},
        handler=lambda: get_current_datetime(),
    )
)
register_tool(
    ToolDefinition(
        name="get_weather",
        display_name="Weather",
        category="information",
        description=(
            "Get current weather for a city. If the user asks about 'here', "
            "'today', or the weather without naming a place, leave city empty "
            "and the user's saved location will be used."
        ),
        parameters={
            "type": "object",
            "properties": {
                "city": {
                    "type": "string",
                    "description": "Optional city name; omit to use the user's detected location.",
                },
            },
            "required": [],
        },
        handler=_weather_tool,
    )
)
register_tool(
    ToolDefinition(
        name="search_web",
        display_name="Web Search",
        category="information",
        description=(
            "Search the web for recent news or live facts. Use when information "
            "may have changed recently or is not in your knowledge."
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query terms"},
            },
            "required": ["query"],
        },
        handler=lambda query: search_web(query),
    )
)

# Backward-compatible name used by early roadmap drafts.
TOOL_SCHEMAS = get_tool_schemas()
