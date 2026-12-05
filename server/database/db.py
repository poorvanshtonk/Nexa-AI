import logging
from contextlib import contextmanager
from typing import Generator, Optional

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from config import (
    DB_MAX_OVERFLOW,
    DB_POOL_SIZE,
    DB_POOL_TIMEOUT,
    SQLALCHEMY_ECHO,
    get_database_url,
)

logger = logging.getLogger(__name__)

_engine: Optional[Engine] = None
_SessionLocal: Optional[sessionmaker[Session]] = None
_db_init_error: Optional[str] = None


def get_engine() -> Engine:
    """Create or return the global SQLAlchemy engine."""
    global _engine, _db_init_error
    if _engine is not None:
        return _engine

    database_url = get_database_url()
    try:
        _engine = create_engine(
            database_url,
            echo=SQLALCHEMY_ECHO,
            pool_pre_ping=True,
            pool_size=DB_POOL_SIZE,
            max_overflow=DB_MAX_OVERFLOW,
            pool_timeout=DB_POOL_TIMEOUT,
            future=True,
        )
        _db_init_error = None
        return _engine
    except Exception as exc:  # pragma: no cover - environment dependent
        _db_init_error = str(exc)
        logger.exception("Failed to create database engine")
        raise


def get_session_factory() -> sessionmaker[Session]:
    """Return a configured session factory."""
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(
            bind=get_engine(),
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
            class_=Session,
        )
    return _SessionLocal


def get_db_session() -> Session:
    """Create a new database session (caller must close or use context manager)."""
    factory = get_session_factory()
    return factory()


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """Provide a transactional scope around a series of operations."""
    session = get_db_session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def check_database_connection() -> tuple[bool, Optional[str]]:
    """Return (ok, error_message) for database connectivity check."""
    global _db_init_error
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        _db_init_error = None
        return True, None
    except Exception as exc:  # pragma: no cover - environment dependent
        _db_init_error = str(exc)
        logger.warning("Database connection check failed: %s", exc)
        return False, str(exc)


def get_db_init_error() -> Optional[str]:
    return _db_init_error


def reset_engine_for_tests() -> None:
    """Reset cached engine/session factory (for tests)."""
    global _engine, _SessionLocal, _db_init_error
    if _engine is not None:
        try:
            _engine.dispose()
        except Exception:
            pass
    _engine = None
    _SessionLocal = None
    _db_init_error = None
