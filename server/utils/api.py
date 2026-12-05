from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from flask import jsonify


def _json_safe(value: Any) -> Any:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    return value


def success_response(data: Any = None, message: Optional[str] = None, status_code: int = 200, **extra: Any):
    payload: dict[str, Any] = {"success": True}
    if message is not None:
        payload["message"] = message
    if data is not None:
        payload["data"] = _json_safe(data)
    if extra:
        payload.update(_json_safe(extra))
    return jsonify(payload), status_code


def error_response(message: str, status_code: int = 400, error_code: Optional[str] = None, details: Any = None):
    payload: dict[str, Any] = {"success": False, "error": {"message": message}}
    if error_code:
        payload["error"]["code"] = error_code
    if details is not None:
        payload["error"]["details"] = _json_safe(details)
    # Backward-compatible convenience keys used by existing frontend patterns
    payload["reply"] = message
    payload["message"] = message
    return jsonify(payload), status_code
