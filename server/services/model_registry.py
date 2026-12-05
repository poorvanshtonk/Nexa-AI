"""Local Ollama model discovery and catalog synchronisation."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Optional

import ollama
from sqlalchemy.exc import SQLAlchemyError

from config import OLLAMA_MODEL
from repositories.model_repository import ModelRepository

logger = logging.getLogger(__name__)

DEFAULT_PROVIDER = "ollama"


@dataclass
class ResolvedModel:
    name: str
    model_id: Optional[Any] = None
    fallback: bool = False


def parse_model_name(full_name: str) -> tuple[str, str]:
    """Split 'qwen2.5:7b' into ('qwen2.5', '7b'); bare names get 'latest'."""
    name = (full_name or "").strip()
    if ":" in name:
        base, version = name.rsplit(":", 1)
        return base or name, version or "latest"
    return name, "latest"


def _as_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if hasattr(value, "__dict__"):
        return dict(vars(value))
    return {}


def discover_installed_models() -> list[dict[str, Any]]:
    """Return local Ollama models. Never raises: chat must survive Ollama being down."""
    try:
        listing = ollama.list()
        models = getattr(listing, "models", None)
        if models is None and isinstance(listing, dict):
            models = listing.get("models", [])
        discovered: list[dict[str, Any]] = []
        for entry in models or []:
            data = _as_dict(entry)
            full_name = str(data.get("model") or data.get("name") or "").strip()
            if not full_name:
                continue
            base, version = parse_model_name(full_name)
            details = _as_dict(data.get("details"))
            discovered.append(
                {
                    "full_name": full_name,
                    "model_name": base,
                    "model_version": version,
                    "digest": str(data.get("digest") or ""),
                    "size": int(data.get("size") or 0),
                    "modified_at": str(data.get("modified_at") or ""),
                    "family": str(details.get("family") or ""),
                    "parameter_size": str(details.get("parameter_size") or ""),
                    "quantization_level": str(details.get("quantization_level") or ""),
                }
            )
        return sorted(discovered, key=lambda item: item["full_name"].lower())
    except Exception as exc:  # noqa: BLE001 - Ollama daemon may be offline
        logger.warning("Could not discover Ollama models: %s", exc)
        return []


def sync_installed_models(session, installed: Optional[list[dict[str, Any]]] = None) -> None:
    """Upsert discovered models into ai_models so conversations can reference them."""
    entries = discover_installed_models() if installed is None else installed
    if not entries:
        return
    repo = ModelRepository(session)
    for entry in entries:
        configuration = {
            "full_name": entry["full_name"],
            "size": entry["size"],
            "digest": entry["digest"],
            "modified_at": entry["modified_at"],
            "family": entry["family"],
            "parameter_size": entry["parameter_size"],
            "quantization_level": entry["quantization_level"],
        }
        repo.upsert(
            provider=DEFAULT_PROVIDER,
            model_name=entry["model_name"],
            model_version=entry["model_version"],
            configuration=configuration,
        )


def available_models(session) -> dict[str, Any]:
    """Catalog payload for GET /models."""
    discovered = discover_installed_models()
    try:
        sync_installed_models(session, discovered)
        repo = ModelRepository(session)
        catalog = [
            {
                "model_id": str(model.model_id),
                "provider": model.provider,
                "name": f"{model.model_name}:{model.model_version}",
                "model_name": model.model_name,
                "model_version": model.model_version,
                "configuration": model.configuration or {},
            }
            for model in repo.list_all()
        ]
    except Exception:  # noqa: BLE001 - an offline DB should still list local models
        logger.exception("Failed to load model catalog from database")
        catalog = [
            {"model_id": None, "provider": DEFAULT_PROVIDER, "name": item["full_name"]}
            for item in discovered
        ]

    if not catalog and not discovered:
        catalog = [{"model_id": None, "provider": DEFAULT_PROVIDER, "name": OLLAMA_MODEL}]

    return {
        "models": catalog,
        "default": OLLAMA_MODEL,
        "ollama_reachable": bool(discovered),
    }


def resolve_model(session, requested_name: Optional[str]) -> ResolvedModel:
    """Resolve a requested model name against installed models, with fallback."""
    discovered = discover_installed_models()
    if discovered:
        try:
            sync_installed_models(session, discovered)
        except SQLAlchemyError:
            logger.exception("Could not sync model catalog during model resolution")

    normalized = (requested_name or "").strip().lower()
    chosen: Optional[dict[str, Any]] = None
    fallback = False

    if normalized:
        for item in discovered:
            full = item["full_name"].lower()
            base = item["model_name"].lower()
            if normalized in {full, base}:
                chosen = item
                break
        if chosen is None:
            fallback = True

    if chosen is None and discovered:
        for item in discovered:
            if item["full_name"].lower() == OLLAMA_MODEL.lower():
                chosen = item
                break
        if chosen is None:
            chosen = discovered[0]
            fallback = True

    name = chosen["full_name"] if chosen else (requested_name or OLLAMA_MODEL).strip() or OLLAMA_MODEL

    model_id: Optional[Any] = None
    if chosen:
        base, version = chosen["model_name"], chosen["model_version"]
    else:
        base, version = parse_model_name(name)
    try:
        model_row = ModelRepository(session).get_by_identity(DEFAULT_PROVIDER, base, version)
        if model_row:
            model_id = model_row.model_id
    except SQLAlchemyError:
        logger.exception("Could not look up resolved model id")

    return ResolvedModel(name=name, model_id=model_id, fallback=fallback)
