"""Web/news search tool.

Structured entry point: search_web(query) for the agentic loop.
get_search_response(message) remains for the legacy keyword router.
"""

from __future__ import annotations

import logging

from ddgs import DDGS

logger = logging.getLogger(__name__)


def search_web(query: str, max_results: int = 3) -> str:
    """Search DuckDuckGo news for live information."""
    query = (query or "").strip()
    if not query:
        return "Please provide a search query."

    try:
        with DDGS() as ddgs:
            results = list(ddgs.news(keywords=query, max_results=max(1, min(int(max_results), 10))))

        if not results:
            return "No recent news found."

        output = []
        for item in results:
            output.append(
                f"• {item.get('title', '')}\n"
                f"{item.get('date', '')}\n"
                f"{item.get('body', '')}"
            )
        return "\n\n".join(output)
    except Exception as exc:
        logger.exception("Search tool failed")
        return f"Search failed: {exc}"


def get_search_response(message):
    """Legacy keyword router with the original news-query heuristics."""
    msg = (message or "").lower()
    triggers = ["latest", "news", "recent", "current", "update"]
    if not any(t in msg for t in triggers):
        return None

    query = (
        msg.replace("get me", "")
        .replace("latest", "")
        .replace("news", "")
        .strip()
    )
    return search_web(f"{query} news 2026")
