"""Database engine and session handling (SQLAlchemy 2.x + psycopg 3).

Two URLs are used (see app/config.py):
  * DATABASE_URL            - the running app (Neon: pooled connection)
  * MIGRATION_DATABASE_URL  - Alembic and bulk imports (Neon: direct connection)
"""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings


class DatabaseNotConfiguredError(RuntimeError):
    pass


class MalformedDatabaseUrlError(ValueError):
    """Raised for URLs that don't parse cleanly. The message never includes any part of the URL."""


def assert_well_formed_url(url: str) -> None:
    """Catch the common mistake of an unencoded '@', ':' or '/' in the password.

    Such a URL silently parses with part of the password as the host name, which would then be
    printed in error messages. The error raised here deliberately contains no part of the URL.
    """
    host = make_url(url).host or ""
    if any(ch in host for ch in "@/:"):
        raise MalformedDatabaseUrlError(
            "Database URL is malformed: the password probably contains '@', ':' or '/'. "
            "Percent-encode them ('@' -> %40, ':' -> %3A, '/' -> %2F) or choose a password with letters and digits only."
        )


def is_pgbouncer_pooled_url(url: str) -> bool:
    """Neon's pooled endpoints have hostnames containing '-pooler'."""
    host = make_url(url).host or ""
    return "-pooler" in host


def create_db_engine(url: str, **kwargs: object) -> Engine:
    """Create an engine for a postgresql+psycopg URL.

    For PgBouncer-pooled URLs, psycopg's automatic server-side prepared statements are
    disabled (prepare_threshold=None). Prepared statements are tied to one server session,
    which transaction pooling doesn't guarantee. This is a precaution, and harmless elsewhere.
    """
    assert_well_formed_url(url)
    parsed = make_url(url)
    if parsed.drivername != "postgresql+psycopg":
        raise ValueError(f"Expected a 'postgresql+psycopg://' URL, got '{parsed.drivername}://'")
    return create_engine(url, pool_pre_ping=True, connect_args=driver_connect_args(url), **kwargs)  # type: ignore[arg-type]


CONNECT_TIMEOUT_SECONDS = 10


def driver_connect_args(url: str) -> dict[str, object]:
    # A connect timeout keeps requests and readiness probes from hanging on an unreachable database.
    args: dict[str, object] = {"connect_timeout": CONNECT_TIMEOUT_SECONDS}
    if is_pgbouncer_pooled_url(url):
        args["prepare_threshold"] = None
    return args


@lru_cache
def get_engine() -> Engine:
    url = get_settings().database_url
    if not url:
        raise DatabaseNotConfiguredError("DATABASE_URL is not set (see backend/.env.example)")
    return create_db_engine(url)


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def get_session() -> Iterator[Session]:
    """FastAPI dependency: one session per request."""
    with get_sessionmaker()() as session:
        yield session
