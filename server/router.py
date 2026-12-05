from __future__ import annotations

from typing import Optional

from config import OLLAMA_MODEL
from tools.datetime_tool import get_datetime_response
from tools.search_tool import get_search_response
from tools.weather_tool import get_weather_response


def route_message(message: str, default_city: str | None = None) -> Optional[str]:
    weather_reply = get_weather_response(message, default_city=default_city)
    if weather_reply:
        return weather_reply

    time_reply = get_datetime_response(message)
    if time_reply:
        return time_reply

    search_reply = get_search_response(message)
    if search_reply:
        return search_reply

    msg = message.lower().strip()
    if "current model" in msg:
        return f"I'm currently using {OLLAMA_MODEL}"

    return None
