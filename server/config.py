import os
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

from persona import build_system_prompt

# Load environment variables from .env file in project root
# Explicitly point to root .env so it works regardless of CWD
env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=env_path)

OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
PORT = int(os.getenv("PORT", "8000"))

# Secret used to sign JWT access tokens. Set a long random value in production.
JWT_SECRET = os.getenv("JWT_SECRET", "nexa-ai-jwt-super-secret-key-2026")

# Jarvis-grade persona, shared with the orchestration and Ollama services.
SYSTEM_PROMPT = build_system_prompt()

WEATHER_API_KEY = os.getenv("WEATHER_API_KEY", "")

# Database configuration (PostgreSQL)
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "nexa_ai")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")

SQLALCHEMY_ECHO = os.getenv("SQLALCHEMY_ECHO", "false").lower() == "true"
DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "5"))
DB_MAX_OVERFLOW = int(os.getenv("DB_MAX_OVERFLOW", "5"))
DB_POOL_TIMEOUT = int(os.getenv("DB_POOL_TIMEOUT", "30"))


def get_database_url() -> str:
    """Return SQLAlchemy database URL for PostgreSQL using psycopg driver."""
    if DATABASE_URL:
        # Allow postgres:// shorthand and normalize to SQLAlchemy psycopg dialect
        if DATABASE_URL.startswith("postgres://"):
            return DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
        if DATABASE_URL.startswith("postgresql://") and "+" not in DATABASE_URL.split("://", 1)[0]:
            return DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
        return DATABASE_URL

    user = quote_plus(DB_USER)
    password = quote_plus(DB_PASSWORD)
    host = DB_HOST
    port = DB_PORT
    name = DB_NAME
    auth = f"{user}:{password}" if DB_PASSWORD != "" else user
    return f"postgresql+psycopg://{auth}@{host}:{port}/{name}"
