from __future__ import annotations

import datetime
import functools
import uuid
from typing import Any, Callable, Optional

import bcrypt
import jwt
from flask import g, request

from config import JWT_SECRET
from database.db import session_scope
from repositories.user_repository import UserRepository
from utils.api import error_response


JWT_ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    """Hash a raw string password with bcrypt."""
    pw_bytes = password.encode("utf-8")
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(pw_bytes, salt).decode("utf-8")


def verify_password(password: str, hashed_password: str) -> bool:
    """Verify a raw password against stored bcrypt hash."""
    if not password or not hashed_password:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user_id: uuid.UUID | str, expires_hours: int = 72) -> str:
    """Generate a signed JWT token with standard subject and expiration claims."""
    now = datetime.datetime.now(datetime.timezone.utc)
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + datetime.timedelta(hours=expires_hours),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> Optional[uuid.UUID]:
    """Decode and validate a JWT access token, returning the user_id UUID."""
    if not token:
        return None
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        sub = payload.get("sub")
        if not sub:
            return None
        return uuid.UUID(str(sub))
    except (jwt.PyJWTError, ValueError):
        return None


def extract_bearer_token() -> Optional[str]:
    """Extract token from Authorization: Bearer <token> header."""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header:
        return None
    parts = auth_header.strip().split()
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1]
    return None


def require_auth(f: Callable) -> Callable:
    """Flask route decorator requiring a valid JWT Bearer token.
    Populates g.current_user and g.user_id on success."""
    @functools.wraps(f)
    def decorated(*args: Any, **kwargs: Any):
        token = extract_bearer_token()
        if not token:
            return error_response(
                "Authentication required. Please log in.",
                status_code=401,
                error_code="unauthorized",
            )

        user_id = decode_access_token(token)
        if not user_id:
            return error_response(
                "Invalid or expired authentication token.",
                status_code=401,
                error_code="invalid_token",
            )

        with session_scope() as session:
            user_repo = UserRepository(session)
            user = user_repo.get_by_id(user_id)
            if not user:
                return error_response(
                    "User account not found.",
                    status_code=401,
                    error_code="user_not_found",
                )
            # Attach user ID to flask global context
            g.user_id = user.user_id
            g.user_profile = user.to_profile_dict()

        return f(*args, **kwargs)

    return decorated
