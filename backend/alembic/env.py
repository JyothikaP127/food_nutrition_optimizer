"""Alembic environment.

Connection URL, in order of precedence:
  1. config.attributes["connection"]   (an open connection passed in by tests)
  2. sqlalchemy.url set on the Config  (tests point this at the *test* database)
  3. Settings.effective_migration_url  (MIGRATION_DATABASE_URL, else DATABASE_URL)

On Neon, MIGRATION_DATABASE_URL must be the direct (non "-pooler") connection string.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection

from app.config import get_settings
from app.db import create_db_engine
from app.models import Base

config = context.config

if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _database_url() -> str:
    url = config.get_main_option("sqlalchemy.url") or get_settings().effective_migration_url
    if not url:
        raise RuntimeError("Set MIGRATION_DATABASE_URL or DATABASE_URL (see backend/.env.example) before migrating.")
    return url


def _run(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_offline() -> None:
    """Emit SQL to stdout instead of executing it (alembic upgrade head --sql)."""
    context.configure(url=_database_url(), target_metadata=target_metadata, literal_binds=True, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        _run(connection)
        return
    engine = create_db_engine(_database_url())
    try:
        with engine.connect() as conn:
            _run(conn)
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
