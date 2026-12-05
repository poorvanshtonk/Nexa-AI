"""Reverse geocoding for the browser-reported device location.

Uses OpenStreetMap Nominatim, which needs no API key. Failures degrade to a
coordinate label so the location flow never blocks login or chat.
"""

from __future__ import annotations

import logging
from typing import Any

import requests

logger = logging.getLogger(__name__)

NOMINATIM_URL = "https://nominatim.openstreetmap.org/reverse"
USER_AGENT = "NexaAI/1.0 (personal assistant; local development)"


def reverse_geocode(latitude: float, longitude: float) -> dict[str, Any]:
    """Resolve coordinates to a human-readable city label."""
    fallback = f"{latitude:.3f}, {longitude:.3f}"
    try:
        response = requests.get(
            NOMINATIM_URL,
            params={
                "lat": latitude,
                "lon": longitude,
                "format": "jsonv2",
                "zoom": 10,
                "addressdetails": 1,
            },
            headers={"User-Agent": USER_AGENT},
            timeout=8,
        )
        data = response.json() if response.content else {}
        address = data.get("address") if isinstance(data, dict) else {}
        address = address if isinstance(address, dict) else {}

        city = (
            address.get("city")
            or address.get("town")
            or address.get("village")
            or address.get("county")
            or ""
        )
        region = address.get("state") or address.get("region") or ""
        country = address.get("country") or ""

        if not city and isinstance(data, dict):
            display_name = str(data.get("display_name") or "").strip()
            city = display_name.split(",")[0].strip() if display_name else ""

        label = ", ".join(part for part in (city or fallback, region, country) if part)
        return {
            "city": (city or fallback).strip(),
            "label": label.strip(),
            "latitude": latitude,
            "longitude": longitude,
            "source": "nominatim" if city else "coordinates",
        }
    except Exception as exc:  # noqa: BLE001 - offline must still return a value
        logger.warning("Reverse geocoding failed: %s", exc)
        return {
            "city": fallback,
            "label": fallback,
            "latitude": latitude,
            "longitude": longitude,
            "source": "coordinates",
        }
