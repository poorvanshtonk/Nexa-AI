from __future__ import annotations

import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from flask import Flask, g, jsonify, request
from flask_cors import CORS
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from config import PORT
from database.db import check_database_connection, get_db_init_error, session_scope
from repositories.conversation_repository import ConversationRepository
from repositories.message_repository import MessageRepository
from repositories.model_repository import ModelRepository
from repositories.tool_repository import ToolRepository
from repositories.user_repository import UserRepository
from services.agent_service import run_agent
from services.model_registry import available_models, resolve_model
from services import native_wake
from tools.location_tool import reverse_geocode
from tools.registry import get_tool
from utils.api import error_response, success_response
from utils.auth import (
    create_access_token,
    decode_access_token,
    extract_bearer_token,
    hash_password,
    require_auth,
    verify_password,
)
from utils.validators import (
    ValidationError,
    parse_uuid,
    require_json_object,
    validate_coordinate,
    validate_email,
    validate_non_empty_string,
    validate_optional_string,
    validate_password,
    validate_preferences_payload,
)

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)


def _auth_error():
    return error_response(
        "Authentication required. Please log in.",
        status_code=401,
        error_code="unauthorized",
    )


PLACEHOLDER_TITLES = {"", "new conversation", "new chat"}


def _is_placeholder_title(title: str | None) -> bool:
    return (title or "").strip().lower() in PLACEHOLDER_TITLES


def _backfill_titles(conv_repo, msg_repo, conversations) -> None:
    """Give older placeholder-titled chats their real title from the first turn."""
    for conversation in conversations:
        if not _is_placeholder_title(conversation.title):
            continue
        first = msg_repo.get_first_user_message(conversation.conversation_id)
        if first and isinstance(first.content, str) and first.content.strip():
            conv_repo.rename(conversation, first.content.strip()[:60])


def _current_user(session):
    """Load the authenticated user inside the route's own transaction.

    There is deliberately no fallback to a global/default user: every data
    route is gated by @require_auth and scoped to the token's user id.
    """
    user_id = getattr(g, "user_id", None)
    if user_id is None:
        return None
    return UserRepository(session).get_by_id(user_id)


def _serialize_message_for_chat(msg: Any) -> dict[str, Any]:
    role = getattr(msg, "role", "assistant")
    sender = "user" if role == "user" else "nexa"
    created_at = getattr(msg, "created_at", None)
    timestamp = created_at.isoformat() if created_at else None
    return {
        "message_id": str(getattr(msg, "message_id")),
        "conversation_id": str(getattr(msg, "conversation_id")),
        "role": role,
        "sender": sender,
        "content": getattr(msg, "content", ""),
        "text": getattr(msg, "content", ""),
        "message_order": getattr(msg, "message_order", None),
        "created_at": timestamp,
        "timestamp": timestamp,
    }


def _conversation_summary(conversation: Any, session=None) -> dict[str, Any]:
    data = conversation.to_dict(include_messages=False)
    if session is not None and getattr(conversation, "model_id", None):
        model = ModelRepository(session).get_by_id(conversation.model_id)
        if model:
            data["model_name"] = f"{model.model_name}:{model.model_version}"
    return data


def _serialize_tool_calls(tool_results) -> list[dict[str, Any]]:
    payload = []
    for result in tool_results or []:
        definition = get_tool(result.name)
        payload.append(
            {
                "name": result.name,
                "display_name": definition.display_name if definition else result.name,
                "arguments": result.arguments,
                "output": result.output,
                "status": result.status,
            }
        )
    return payload


def _log_tool_invocations(session, message_id, tool_results) -> None:
    """Log tool runs in a savepoint so a logging failure cannot undo a chat."""
    if not tool_results:
        return
    try:
        savepoint = session.begin_nested() if hasattr(session, "begin_nested") else None
        try:
            tool_repo = ToolRepository(session)
            for result in tool_results:
                definition = get_tool(result.name)
                integration = tool_repo.ensure_integration(
                    tool_code=result.name,
                    display_name=definition.display_name if definition else result.name,
                    category=definition.category if definition else "external",
                )
                if integration is None:
                    continue
                tool_repo.log_invocation(
                    message_id=message_id,
                    tool_id=integration.tool_id,
                    arguments=result.arguments,
                    output=result.output,
                    status=result.status,
                )
            if savepoint is not None:
                savepoint.commit()
        except Exception:  # noqa: BLE001 - best-effort telemetry
            if savepoint is not None:
                savepoint.rollback()
            logger.exception("Failed to log tool invocations")
    except Exception:  # noqa: BLE001 - fake sessions in tests may lack savepoints
        logger.exception("Tool invocation logging skipped")


@app.errorhandler(ValidationError)
def handle_validation_error(exc: ValidationError):
    return error_response(str(exc), status_code=400, error_code="validation_error")


@app.errorhandler(404)
def handle_not_found(_exc):
    return error_response("Resource not found.", status_code=404, error_code="not_found")


@app.errorhandler(Exception)
def handle_unexpected_error(_exc):
    logger.exception("Unhandled server error")
    return error_response(
        "An unexpected server error occurred.",
        status_code=500,
        error_code="internal_error",
    )


# -----------------------------
# Native wake signal (browser mic stays closed until this fires)
# -----------------------------

@app.get("/voice/wake")
@require_auth
def voice_wake():
    active_param = (request.args.get("active", "true") or "true").strip().lower()
    ensure_active = active_param not in {"false", "0", "no"}
    command_only = (request.args.get("mode", "wake") or "wake").strip().lower() == "command"
    if command_only:
        status = native_wake.consume_status(
            ensure_active=ensure_active,
            command_only=True,
        )
    else:
        status = native_wake.consume_status(ensure_active=ensure_active)
    return success_response(status)


@app.post("/voice/wake/stop")
@require_auth
def voice_wake_stop():
    native_wake.stop()
    return success_response(native_wake.status())


@app.get("/health")
def health():
    db_ok, db_error = check_database_connection()
    status_code = 200 if db_ok else 503
    payload = {
        "service": "nexa-ai-server",
        "database": {"connected": db_ok},
    }
    if not db_ok:
        payload["database"]["error"] = "Database connection unavailable."
    return jsonify({"success": db_ok, "data": payload}), status_code


# -----------------------------
# Authentication APIs
# -----------------------------

@app.post("/auth/register")
def register():
    data = require_json_object(request.get_json(silent=True))
    name = validate_non_empty_string(data.get("name"), "Name", max_length=100)
    email = validate_email(data.get("email"))
    password = validate_password(data.get("password"), min_length=6)
    city = validate_optional_string(data.get("city"), "City", max_length=100)

    try:
        with session_scope() as session:
            user_repo = UserRepository(session)
            existing = user_repo.get_by_email(email)
            if existing:
                return error_response(
                    "An account with this email already exists.",
                    status_code=409,
                    error_code="email_exists",
                )

            pwd_hash = hash_password(password)
            user = user_repo.create_user(
                name=name, email=email, password_hash=pwd_hash, city=city
            )
            token = create_access_token(user.user_id)
            return success_response(
                {"token": token, "user": user.to_profile_dict()},
                status_code=201,
            )
    except SQLAlchemyError:
        logger.exception("Registration failed")
        return error_response(
            "Failed to create user account.", status_code=503, error_code="database_error"
        )


@app.post("/auth/login")
def login():
    data = require_json_object(request.get_json(silent=True))
    email = validate_email(data.get("email"))
    password = validate_non_empty_string(data.get("password"), "Password", max_length=128)

    try:
        with session_scope() as session:
            user_repo = UserRepository(session)
            user = user_repo.get_by_email(email)
            if not user or not user.password_hash or not verify_password(
                password, user.password_hash
            ):
                return error_response(
                    "Invalid email or password.",
                    status_code=401,
                    error_code="invalid_credentials",
                )

            token = create_access_token(user.user_id)
            return success_response({"token": token, "user": user.to_profile_dict()})
    except SQLAlchemyError:
        logger.exception("Login failed")
        return error_response(
            "Authentication service temporarily unavailable.",
            status_code=503,
            error_code="database_error",
        )


@app.get("/auth/me")
@require_auth
def get_current_user():
    return success_response(g.user_profile)


# -----------------------------
# Model catalog
# -----------------------------

@app.get("/models")
@require_auth
def list_models():
    try:
        with session_scope() as session:
            if _current_user(session) is None:
                return _auth_error()
            return success_response(available_models(session))
    except SQLAlchemyError:
        logger.exception("Failed to load models")
        return error_response("Failed to load available models.", status_code=503, error_code="database_error")


# -----------------------------
# Device location
# -----------------------------

def _location_payload(user, preferences: dict[str, str]) -> dict[str, Any]:
    city = preferences.get("location_city") or user.city or ""
    return {
        "city": city,
        "label": preferences.get("location_label") or city,
        "latitude": preferences.get("location_lat") or None,
        "longitude": preferences.get("location_lon") or None,
        "source": preferences.get("location_source") or ("profile" if city else "unset"),
        "detected_at": preferences.get("location_detected_at") or None,
    }


@app.get("/location")
@require_auth
def get_location():
    try:
        with session_scope() as session:
            user = _current_user(session)
            if user is None:
                return _auth_error()
            user_repo = UserRepository(session)
            prefs = user_repo.get_preferences_dict(user.user_id)
            return success_response(_location_payload(user, prefs))
    except SQLAlchemyError:
        logger.exception("Failed to load location")
        return error_response("Failed to load location.", status_code=503, error_code="database_error")


@app.post("/location")
@require_auth
def set_location():
    data = require_json_object(request.get_json(silent=True))
    latitude = validate_coordinate(data.get("latitude"), "latitude", -90.0, 90.0)
    longitude = validate_coordinate(data.get("longitude"), "longitude", -180.0, 180.0)

    resolved = reverse_geocode(latitude, longitude)
    try:
        with session_scope() as session:
            user = _current_user(session)
            if user is None:
                return _auth_error()
            user_repo = UserRepository(session)
            user_repo.update_profile(user, city=resolved["city"])
            saved = user_repo.upsert_preferences(
                user.user_id,
                {
                    "location_city": resolved["city"],
                    "location_label": resolved["label"],
                    "location_lat": f"{latitude:.6f}",
                    "location_lon": f"{longitude:.6f}",
                    "location_source": resolved["source"],
                    "location_detected_at": datetime.now(timezone.utc).isoformat(),
                },
            )
            payload = _location_payload(user, saved)
            payload["profile"] = _profile_payload(user, saved)
            return success_response(payload)
    except SQLAlchemyError:
        logger.exception("Failed to save location")
        return error_response("Failed to save location.", status_code=503, error_code="database_error")


# -----------------------------
# Conversation APIs
# -----------------------------

@app.post("/conversations")
@require_auth
def create_conversation():
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return error_response("Request body must be a JSON object.", status_code=400)

    title = validate_optional_string(data.get("title"), "title", max_length=200) if data else None
    requested_model = (
        validate_optional_string(data.get("model"), "model", max_length=120) if data else None
    )
    try:
        with session_scope() as session:
            user = _current_user(session)
            if user is None:
                return _auth_error()
            resolved = resolve_model(session, requested_model) if requested_model else None
            model_id = resolved.model_id if resolved else None
            conv_repo = ConversationRepository(session)
            conversation = conv_repo.create(
                user_id=user.user_id,
                title=title or "New conversation",
                model_id=model_id,
            )
            return success_response(
                _conversation_summary(conversation, session), status_code=201
            )
    except SQLAlchemyError:
        logger.exception("Failed to create conversation")
        return error_response(
            "Failed to create conversation.", status_code=503, error_code="database_error"
        )


@app.get("/conversations")
@require_auth
def list_conversations():
    include_archived_raw = request.args.get("include_archived", "true").lower()
    include_archived = include_archived_raw not in {"false", "0", "no"}
    try:
        with session_scope() as session:
            user = _current_user(session)
            if user is None:
                return _auth_error()
            conv_repo = ConversationRepository(session)
            msg_repo = MessageRepository(session)
            conversations = conv_repo.list_for_user(
                user.user_id, include_archived=include_archived
            )
            _backfill_titles(conv_repo, msg_repo, conversations)
            return success_response(
                [_conversation_summary(c, session) for c in conversations]
            )
    except SQLAlchemyError:
        logger.exception("Failed to list conversations")
        return error_response(
            "Failed to load conversations.", status_code=503, error_code="database_error"
        )


@app.get("/conversations/<conversation_id>")
@require_auth
def get_conversation(conversation_id: str):
    conv_uuid = parse_uuid(conversation_id, "conversation_id")
    try:
        with session_scope() as session:
            user = _current_user(session)
            if user is None:
                return _auth_error()
            conv_repo = ConversationRepository(session)
            msg_repo = MessageRepository(session)
            conversation = conv_repo.get_for_user(conv_uuid, user.user_id)
            if not conversation:
                return error_response(
                    "Conversation not found.", status_code=404, error_code="not_found"
                )
            messages = msg_repo.list_for_conversation(conversation.conversation_id)
            data = _conversation_summary(conversation, session)
            data["messages"] = [_serialize_message_for_chat(m) for m in messages]
            return success_response(data)
    except SQLAlchemyError:
        logger.exception("Failed to get conversation")
        return error_response(
            "Failed to load conversation.", status_code=503, error_code="database_error"
        )


@app.patch("/conversations/<conversation_id>")
@require_auth
def patch_conversation(conversation_id: str):
    conv_uuid = parse_uuid(conversation_id, "conversation_id")
    data = require_json_object(request.get_json(silent=True))
    title = data.get("title")
    is_archived = data.get("is_archived")
    requested_model = validate_optional_string(data.get("model"), "model", max_length=120)

    if title is None and is_archived is None and requested_model is None:
        return error_response("No valid fields provided for update.", status_code=400)

    new_title = (
        validate_non_empty_string(title, "title", max_length=200)
        if title is not None
        else None
    )
    if is_archived is not None and not isinstance(is_archived, bool):
        return error_response("is_archived must be a boolean.", status_code=400)

    try:
        with session_scope() as session:
            user = _current_user(session)
            if user is None:
                return _auth_error()
            conv_repo = ConversationRepository(session)
            conversation = conv_repo.get_for_user(conv_uuid, user.user_id)
            if not conversation:
                return error_response(
                    "Conversation not found.", status_code=404, error_code="not_found"
                )
            if new_title is not None:
                conv_repo.rename(conversation, new_title)
            if is_archived is not None:
                conv_repo.set_archived(conversation, is_archived)
            if requested_model:
                resolved = resolve_model(session, requested_model)
                conv_repo.set_model(conversation, resolved.model_id)
            session.flush()
            return success_response(_conversation_summary(conversation, session))
    except SQLAlchemyError:
        logger.exception("Failed to update conversation")
        return error_response(
            "Failed to update conversation.", status_code=503, error_code="database_error"
        )


@app.delete("/conversations/<conversation_id>")
@require_auth
def delete_conversation(conversation_id: str):
    conv_uuid = parse_uuid(conversation_id, "conversation_id")
    try:
        with session_scope() as session:
            user = _current_user(session)
            if user is None:
                return _auth_error()
            conv_repo = ConversationRepository(session)
            conversation = conv_repo.get_for_user(conv_uuid, user.user_id)
            if not conversation:
                return error_response(
                    "Conversation not found.", status_code=404, error_code="not_found"
                )
            conv_repo.delete(conversation)
            return success_response({"conversation_id": str(conv_uuid), "deleted": True})
    except SQLAlchemyError:
        logger.exception("Failed to delete conversation")
        return error_response(
            "Failed to delete conversation.", status_code=503, error_code="database_error"
        )


@app.post("/conversations/<conversation_id>/archive")
@require_auth
def archive_conversation(conversation_id: str):
    conv_uuid = parse_uuid(conversation_id, "conversation_id")
    data = request.get_json(silent=True) or {}
    archived = data.get("archived", True) if isinstance(data, dict) else True
    if not isinstance(archived, bool):
        return error_response("archived must be a boolean.", status_code=400)
    try:
        with session_scope() as session:
            user = _current_user(session)
            if user is None:
                return _auth_error()
            conv_repo = ConversationRepository(session)
            conversation = conv_repo.get_for_user(conv_uuid, user.user_id)
            if not conversation:
                return error_response(
                    "Conversation not found.", status_code=404, error_code="not_found"
                )
            conv_repo.set_archived(conversation, archived)
            return success_response(_conversation_summary(conversation, session))
    except SQLAlchemyError:
        logger.exception("Failed to archive conversation")
        return error_response(
            "Failed to update conversation archive state.",
            status_code=503,
            error_code="database_error",
        )


# -----------------------------
# Chat API (Jarvis orchestration)
# -----------------------------

@app.post("/chat")
@require_auth
def chat():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return error_response(
            "Request body must be a JSON object.",
            status_code=400,
            error_code="validation_error",
        )

    message = validate_non_empty_string(data.get("message", ""), "message", max_length=10000)
    conversation_id_raw = data.get("conversation_id")
    conv_uuid: Optional[uuid.UUID] = None
    if conversation_id_raw:
        conv_uuid = parse_uuid(conversation_id_raw, "conversation_id")
    requested_model = validate_optional_string(data.get("model"), "model", max_length=120)

    try:
        with session_scope() as session:
            user = _current_user(session)
            if user is None:
                return _auth_error()

            resolved = resolve_model(session, requested_model)
            conv_repo = ConversationRepository(session)
            msg_repo = MessageRepository(session)
            conversation = None
            created_conversation = False
            title_seed = message[:60].strip() or "New conversation"
            if conv_uuid is not None:
                conversation = conv_repo.get_for_user(conv_uuid, user.user_id)
                if not conversation:
                    return error_response(
                        "Conversation not found.", status_code=404, error_code="not_found"
                    )
                if requested_model and resolved.model_id and conversation.model_id != resolved.model_id:
                    conv_repo.set_model(conversation, resolved.model_id)

                # Conversations created by "New chat" start with a placeholder
                # title. Give them the first message as their real history label.
                prior_messages = msg_repo.get_recent_history_items(
                    conversation.conversation_id, limit=1
                )
                if not prior_messages and _is_placeholder_title(conversation.title):
                    conv_repo.rename(conversation, title_seed)
            else:
                conversation = conv_repo.create(
                    user_id=user.user_id,
                    title=title_seed,
                    model_id=resolved.model_id,
                )
                created_conversation = True

            user_msg = msg_repo.create(
                conversation_id=conversation.conversation_id,
                role="user",
                content=message,
            )

            history_items = msg_repo.get_recent_history_items(
                conversation.conversation_id,
                limit=21,
                exclude_message_ids={user_msg.message_id},
            )

            agent_result = run_agent(
                message,
                history_items=history_items,
                model_name=resolved.name,
                user_name=user.name,
                user_city=user.city,
            )

            assistant_msg = msg_repo.create(
                conversation_id=conversation.conversation_id,
                role="assistant",
                content=agent_result.reply,
            )
            _log_tool_invocations(session, assistant_msg.message_id, agent_result.tool_results)

            conv_repo.touch(conversation)
            session.flush()

            response_data = {
                "reply": agent_result.reply,
                "conversation_id": str(conversation.conversation_id),
                "conversation": _conversation_summary(conversation, session),
                "user_message": _serialize_message_for_chat(user_msg),
                "assistant_message": _serialize_message_for_chat(assistant_msg),
                "source": agent_result.source,
                "model": agent_result.model,
                "tool_calls": _serialize_tool_calls(agent_result.tool_results),
                "model_fallback": resolved.fallback,
                "created_conversation": created_conversation,
            }
            return jsonify({"success": True, **response_data}), 200

    except ValidationError:
        raise
    except SQLAlchemyError:
        logger.exception("Database error during chat request")
        return error_response(
            "Failed to persist chat data.", status_code=503, error_code="database_error"
        )
    except Exception:
        logger.exception("Unexpected chat endpoint error")
        return error_response(
            "Failed to process chat request.", status_code=500, error_code="internal_error"
        )


# -----------------------------
# Profile & Preferences APIs
# -----------------------------

def _profile_payload(user, preferences: dict[str, str]) -> dict[str, Any]:
    return {
        "user_id": str(user.user_id),
        "name": user.name or "",
        "city": user.city or "",
        "preferences": preferences,
        "created_at": user.created_at.isoformat() if user.created_at else None,
        "updated_at": user.updated_at.isoformat() if user.updated_at else None,
    }


@app.get("/profile")
@require_auth
def get_profile():
    try:
        with session_scope() as session:
            user = _current_user(session)
            if user is None:
                return _auth_error()
            user_repo = UserRepository(session)
            prefs = user_repo.get_preferences_dict(user.user_id)
            return success_response(_profile_payload(user, prefs))
    except SQLAlchemyError:
        logger.exception("Failed to load profile")
        return error_response("Failed to load profile.", status_code=503, error_code="database_error")


@app.put("/profile")
@require_auth
def update_profile():
    data = require_json_object(request.get_json(silent=True))
    name = validate_optional_string(data.get("name"), "name", max_length=200)
    city = validate_optional_string(data.get("city"), "city", max_length=200)

    if name is not None and name == "":
        return error_response("name cannot be empty.", status_code=400)
    if name is None and city is None:
        return error_response("No profile fields provided.", status_code=400)

    try:
        with session_scope() as session:
            user = _current_user(session)
            if user is None:
                return _auth_error()
            user_repo = UserRepository(session)
            user_repo.update_profile(user, name=name, city=city if "city" in data else None)
            prefs = user_repo.get_preferences_dict(user.user_id)
            return success_response(_profile_payload(user, prefs))
    except IntegrityError:
        logger.exception("Profile update integrity error")
        return error_response(
            "Profile update failed due to invalid data.",
            status_code=400,
            error_code="integrity_error",
        )
    except SQLAlchemyError:
        logger.exception("Failed to update profile")
        return error_response("Failed to update profile.", status_code=503, error_code="database_error")


@app.get("/preferences")
@require_auth
def get_preferences():
    try:
        with session_scope() as session:
            user = _current_user(session)
            if user is None:
                return _auth_error()
            user_repo = UserRepository(session)
            prefs = user_repo.get_preferences_dict(user.user_id)
            return success_response({"user_id": str(user.user_id), "preferences": prefs})
    except SQLAlchemyError:
        logger.exception("Failed to load preferences")
        return error_response(
            "Failed to load preferences.", status_code=503, error_code="database_error"
        )


@app.put("/preferences")
@require_auth
def update_preferences():
    data = require_json_object(request.get_json(silent=True))
    prefs_payload = data.get("preferences", data)
    prefs = validate_preferences_payload(prefs_payload)

    if "theme" in prefs and prefs["theme"] not in {"dark", "light"}:
        return error_response("theme must be 'dark' or 'light'.", status_code=400)

    try:
        with session_scope() as session:
            user = _current_user(session)
            if user is None:
                return _auth_error()
            user_repo = UserRepository(session)
            saved = user_repo.upsert_preferences(user.user_id, prefs)
            return success_response({"user_id": str(user.user_id), "preferences": saved})
    except SQLAlchemyError:
        logger.exception("Failed to update preferences")
        return error_response(
            "Failed to update preferences.", status_code=503, error_code="database_error"
        )


if __name__ == "__main__":
    ok, err = check_database_connection()
    if not ok:
        logger.warning("Starting server without active DB connection: %s", err or get_db_init_error())
    app.run(host="0.0.0.0", port=PORT, debug=os.getenv("FLASK_DEBUG", "false").lower() == "true")
