"""Agentic orchestration core.

The model decides which tools to call, the registry executes them, and the
results are fed back for a grounded final answer. Tool calls are logged by the
chat route, never here, so this service stays usable without a database.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Iterable, Optional

import ollama

from config import OLLAMA_MODEL
from persona import build_system_prompt
from router import route_message
from services.ollama_service import generate_reply
from tools.registry import ToolResult, execute_tool, get_tool_schemas

logger = logging.getLogger(__name__)


@dataclass
class AgentResult:
    reply: str
    source: str  # agent | ollama | tool
    model: str
    tool_results: list[ToolResult] = field(default_factory=list)


def _normalize_history(history_items: Optional[Iterable[dict]]) -> list[dict[str, str]]:
    normalized: list[dict[str, str]] = []
    for item in history_items or []:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = item.get("content")
        if isinstance(role, str) and isinstance(content, str):
            normalized.append({"role": role, "content": content})
    return normalized


def _coerce_arguments(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {}
        except (ValueError, TypeError):
            return {}
    return {}


def _extract_tool_calls(message: Any) -> list[dict[str, Any]]:
    """Read tool calls from an Ollama message (dict or SDK object)."""
    raw_calls = message.get("tool_calls") if isinstance(message, dict) else getattr(message, "tool_calls", None)
    calls: list[dict[str, Any]] = []
    for item in raw_calls or []:
        if isinstance(item, dict):
            function = item.get("function", item)
            name = function.get("name")
            arguments = function.get("arguments", {})
        else:
            function = getattr(item, "function", None)
            name = getattr(function, "name", None) if function is not None else None
            arguments = getattr(function, "arguments", {}) if function is not None else {}
        if isinstance(name, str) and name.strip():
            calls.append(
                {
                    "name": name.strip(),
                    "arguments": _coerce_arguments(arguments),
                }
            )
    return calls


def _message_value(response: Any, key: str) -> Any:
    if isinstance(response, dict):
        return response.get(key)
    return getattr(response, key, None)


def _message_content(message: Any) -> str:
    if isinstance(message, dict):
        content = message.get("content", "")
    else:
        content = getattr(message, "content", "")
    return content if isinstance(content, str) else str(content or "")


def _legacy_fallback(
    message: str,
    history_items: Optional[Iterable[dict]],
    model_name: str,
    system_prompt: str,
    tool_results: list[ToolResult],
    user_city: Optional[str] = None,
) -> AgentResult:
    """Keep Nexa useful when the model/SDK cannot do native tool calling."""
    tool_reply = route_message(message, default_city=user_city)
    if tool_reply:
        return AgentResult(reply=tool_reply, source="tool", model=model_name, tool_results=tool_results)
    reply = generate_reply(
        message,
        history_items=history_items,
        model_name=model_name,
        system_prompt=system_prompt,
    )
    return AgentResult(reply=reply, source="ollama", model=model_name, tool_results=tool_results)


def run_agent(
    message: str,
    history_items: Optional[Iterable[dict]] = None,
    model_name: Optional[str] = None,
    user_name: Optional[str] = None,
    user_city: Optional[str] = None,
    max_tool_rounds: int = 4,
) -> AgentResult:
    """Run the tool-calling loop and return the final answer plus tool metadata."""
    chosen_model = model_name or OLLAMA_MODEL
    system_prompt = build_system_prompt(user_name, user_city)
    history = _normalize_history(history_items)
    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    messages.extend(history)
    messages.append({"role": "user", "content": message})

    tool_results: list[ToolResult] = []
    schemas = get_tool_schemas()

    try:
        for round_index in range(max_tool_rounds + 1):
            use_tools = round_index < max_tool_rounds and bool(schemas)
            request_kwargs: dict[str, Any] = {
                "model": chosen_model,
                "messages": messages,
            }
            if use_tools:
                request_kwargs["tools"] = schemas

            response = ollama.chat(**request_kwargs)
            response_message = _message_value(response, "message")
            if response_message is None:
                raise RuntimeError("Ollama returned no message")

            calls = _extract_tool_calls(response_message) if use_tools else []
            content = _message_content(response_message)

            if not calls:
                if not content.strip() and tool_results:
                    content = "I completed the requested checks but could not summarise them."
                return AgentResult(
                    reply=content or "I'm here. Could you rephrase that?",
                    source="agent" if tool_results else "ollama",
                    model=chosen_model,
                    tool_results=tool_results,
                )

            messages.append(
                {
                    "role": "assistant",
                    "content": content,
                    "tool_calls": [
                        {"function": {"name": call["name"], "arguments": call["arguments"]}}
                        for call in calls
                    ],
                }
            )

            for call in calls:
                result = execute_tool(
                    call["name"],
                    call["arguments"],
                    context={"city": user_city},
                )
                tool_results.append(result)
                messages.append({"role": "tool", "content": result.output})

        # Safety net: one final no-tools call if the model kept calling tools.
        response = ollama.chat(model=chosen_model, messages=messages)
        content = _message_content(_message_value(response, "message"))
        return AgentResult(
            reply=content or "I ran the requested checks. Ask me for the details you need.",
            source="agent",
            model=chosen_model,
            tool_results=tool_results,
        )
    except Exception as exc:  # noqa: BLE001 - degrade gracefully, never crash chat
        logger.warning("Agentic loop unavailable (%s); using fallback path", exc)
        return _legacy_fallback(
            message, history, chosen_model, system_prompt, tool_results, user_city=user_city
        )
