from __future__ import annotations

import math
import re
import uuid
from typing import Any


class ValidationError(ValueError):
    """Raised when request input is invalid."""


EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def parse_uuid(value: Any, field_name: str = "id") -> uuid.UUID:
    try:
        return uuid.UUID(str(value))
    except Exception as exc:
        raise ValidationError(f"Invalid {field_name}. Expected a UUID.") from exc


def require_json_object(data: Any) -> dict:
    if not isinstance(data, dict):
        raise ValidationError("Request body must be a JSON object.")
    return data


def validate_non_empty_string(value: Any, field_name: str, max_length: int = 5000) -> str:
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} must be a string.")
    stripped = value.strip()
    if not stripped:
        raise ValidationError(f"{field_name} cannot be empty.")
    if len(stripped) > max_length:
        raise ValidationError(f"{field_name} must be at most {max_length} characters.")
    return stripped


def validate_optional_string(value: Any, field_name: str, max_length: int = 500) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} must be a string.")
    stripped = value.strip()
    if len(stripped) > max_length:
        raise ValidationError(f"{field_name} must be at most {max_length} characters.")
    return stripped


def validate_email(value: Any) -> str:
    if not isinstance(value, str):
        raise ValidationError("Email must be a string.")
    normalized = value.strip().lower()
    if not normalized:
        raise ValidationError("Email cannot be empty.")
    if len(normalized) > 255:
        raise ValidationError("Email is too long.")
    if not EMAIL_REGEX.match(normalized):
        raise ValidationError("Invalid email address format.")
    return normalized


def validate_password(value: Any, min_length: int = 6) -> str:
    if not isinstance(value, str):
        raise ValidationError("Password must be a string.")
    if len(value) < min_length:
        raise ValidationError(f"Password must be at least {min_length} characters long.")
    if len(value) > 128:
        raise ValidationError("Password cannot exceed 128 characters.")
    return value


def validate_coordinate(value: Any, field_name: str, minimum: float, maximum: float) -> float:
    """Validate a latitude/longitude value from a JSON payload."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValidationError(f"{field_name} must be a number.")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{field_name} must be a number.") from exc
    if not math.isfinite(number) or not minimum <= number <= maximum:
        raise ValidationError(f"{field_name} must be between {minimum} and {maximum}.")
    return number


def validate_preferences_payload(prefs: Any) -> dict[str, str]:
    if not isinstance(prefs, dict):
        raise ValidationError("preferences must be an object.")
    normalized: dict[str, str] = {}
    for key, value in prefs.items():
        if not isinstance(key, str) or not key.strip():
            raise ValidationError("Preference keys must be non-empty strings.")
        k = key.strip()
        if len(k) > 100:
            raise ValidationError(f"Preference key '{k}' is too long.")
        if not isinstance(value, str):
            raise ValidationError(f"Preference '{k}' must be a string value.")
        if len(value) > 2000:
            raise ValidationError(f"Preference '{k}' value is too long.")
        normalized[k] = value
    return normalized
