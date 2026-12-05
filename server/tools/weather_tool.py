"""Weather tool.

Structured entry point: fetch_weather(city) is what the agentic loop calls.
get_weather_response(message) remains as the legacy keyword-routing fallback.
"""

from __future__ import annotations

import logging

import requests

from config import WEATHER_API_KEY

logger = logging.getLogger(__name__)


def fetch_weather(city: str) -> str:
    """Fetch current weather for an explicit city name."""
    city = (city or "").strip()
    if not city:
        return "Please specify a city."

    try:
        url = "https://api.openweathermap.org/data/2.5/weather"
        params = {
            "q": city,
            "appid": WEATHER_API_KEY,
            "units": "metric",
        }
        response = requests.get(url, params=params, timeout=10)
        data = response.json() if response.content else {}

        if str(data.get("cod")) != "200":
            error_msg = data.get("message", "unknown error")
            logger.warning("Weather API error for city=%s cod=%s", city, data.get("cod"))
            return f"Could not fetch weather for {city}: {error_msg}"

        temp = data["main"]["temp"]
        desc = data["weather"][0]["description"]
        humidity = data["main"]["humidity"]

        return (
            f"Weather in {city.title()}:\n"
            f"🌡 Temperature: {temp}°C\n"
            f"☁ Condition: {desc}\n"
            f"💧 Humidity: {humidity}%"
        )
    except requests.exceptions.ConnectionError:
        logger.exception("Weather tool connection error")
        return "Weather error: Could not connect to weather service."
    except requests.exceptions.Timeout:
        logger.exception("Weather tool timeout")
        return "Weather error: Request timed out."
    except Exception:
        logger.exception("Weather tool unexpected error")
        return "Weather error: Unable to fetch weather right now."


def get_weather_response(message, default_city: str | None = None):
    """Legacy keyword router: extract a city from prose, else use saved city."""
    msg = (message or "").lower()
    triggers = ["weather", "temperature", "forecast"]
    if not any(word in msg for word in triggers):
        return None

    city = None
    words = msg.split()
    if "in" in words:
        idx = words.index("in")
        city = " ".join(words[idx + 1 :])
        city = city.replace("currently", "").replace("today", "").strip()

    if not city and default_city:
        city = str(default_city).strip()

    if not city:
        return "I don't have a location saved for you yet. Tell me your city or ask me to detect your location."
    return fetch_weather(city)
