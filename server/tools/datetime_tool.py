"""Date/time tool.

Structured entry point: get_current_datetime() for the agentic loop.
get_datetime_response(message) remains for the legacy keyword router.
"""

from __future__ import annotations

from datetime import datetime


def get_current_datetime() -> str:
    """Return the host's current date, weekday and time."""
    now = datetime.now()
    return (
        f"Current date and time: {now.strftime('%A, %d %B %Y')}, "
        f"{now.strftime('%I:%M %p')}"
    )


def get_datetime_response(message):
    """Legacy keyword router for plain time/date questions."""
    msg = (message or "").lower().strip()

    time_queries = ["time", "current time", "what time"]
    date_queries = ["date", "today date", "what day is it", "today", "current date"]

    if any(query in msg for query in time_queries):
        return f"Current time: {datetime.now().strftime('%I:%M %p')}"
    if any(query in msg for query in date_queries):
        return f"Today is {datetime.now().strftime('%A, %d %B %Y')}"
    return None
