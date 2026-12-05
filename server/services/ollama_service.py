from __future__ import annotations

import logging
from typing import Iterable, Optional

import ollama

from config import OLLAMA_MODEL
from persona import build_system_prompt

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = build_system_prompt()


def _normalize_history_items(history_items: Optional[Iterable[dict]]) -> list[dict]:
    normalized: list[dict] = []
    if not history_items:
        return normalized
    for item in history_items:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = item.get("content")
        if isinstance(role, str) and isinstance(content, str):
            normalized.append({"role": role, "content": content})
    return normalized


def generate_reply(
    message: str,
    history_items: Optional[Iterable[dict]] = None,
    model_name: Optional[str] = None,
    system_prompt: Optional[str] = None,
) -> str:
    """Generate a reply from Ollama using provided conversation history.

    Args:
        message: Current user message.
        history_items: Optional iterable of {"role","content"} dicts. If omitted, falls back
            to legacy global JSON history for backward compatibility.
        model_name: Optional Ollama model override; defaults to OLLAMA_MODEL.
        system_prompt: Optional persona override; defaults to the Jarvis persona.
    """

    messages = [
        {
            "role": "system",
            "content": system_prompt or SYSTEM_PROMPT,
        }
    ]

    if history_items is None:
        # Legacy fallback (pre-DB integration / compatibility path)
        try:
            from memory.conversation import get_history  # local import to avoid hard dependency

            messages.extend(_normalize_history_items(get_history()))
        except Exception:
            logger.exception("Failed to load legacy history fallback")
    else:
        messages.extend(_normalize_history_items(history_items))

    messages.append({"role": "user", "content": message})

    response = ollama.chat(
        model=model_name or OLLAMA_MODEL,
        messages=messages,
    )

    return response["message"]["content"]
