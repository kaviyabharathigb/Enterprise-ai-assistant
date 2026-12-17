from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


class DatabaseNotConfiguredError(RuntimeError):
    """Raised when a database-backed request has no DATABASE_URL."""


@lru_cache(maxsize=4)
def get_engine(database_url: str) -> Engine:
    """Create and reuse an engine without logging the credential-bearing URL."""
    return create_engine(database_url, pool_pre_ping=True)


def get_db_session() -> Generator[Session, None, None]:
    database_url = get_settings().database_url
    if database_url is None or not database_url.get_secret_value().strip():
        raise DatabaseNotConfiguredError("DATABASE_URL is not configured")

    engine = get_engine(database_url.get_secret_value())
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    session = session_factory()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
