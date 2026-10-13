"""Shared fixtures.

Database tests use ONLY TEST_DATABASE_URL (from the environment or backend/.env):
  * not set            -> database tests are skipped; all other tests still run
  * set but unsafe     -> database tests fail immediately, before connecting (see tests/db_safety.py)
Each test session creates its own schema (test_run_<random>) inside the test database, migrates it
with Alembic, and drops only that schema afterwards. Each test runs in a transaction that is rolled back.
"""

import uuid
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

from app.config import BACKEND_DIR
from tests.db_safety import UnsafeTestDatabaseError, validate_test_database_url


class _TestDatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore")
    test_database_url: str | None = None
    database_url: str | None = None
    migration_database_url: str | None = None


def alembic_config(connection=None) -> Config:  # type: ignore[no-untyped-def]
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.attributes["configure_logger"] = False
    if connection is not None:
        cfg.attributes["connection"] = connection
    return cfg


def schema_engine(url: str, schema: str) -> Engine:
    """Engine whose connections only see the given schema (search_path)."""
    return create_engine(url, connect_args={"options": f"-csearch_path={schema}"})


@pytest.fixture(scope="session")
def test_database_url() -> str:
    settings = _TestDatabaseSettings()
    if not settings.test_database_url:
        pytest.skip("TEST_DATABASE_URL is not set; database tests skipped")
    try:
        validate_test_database_url(settings.test_database_url, settings.database_url, settings.migration_database_url)
    except UnsafeTestDatabaseError as exc:
        pytest.fail(f"Unsafe test database configuration: {exc}", pytrace=False)
    return settings.test_database_url


@pytest.fixture(scope="session")
def migrated_engine(test_database_url: str) -> Iterator[Engine]:
    schema = f"test_run_{uuid.uuid4().hex[:12]}"
    admin = create_engine(test_database_url)
    with admin.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = schema_engine(test_database_url, schema)
    try:
        with engine.begin() as conn:
            command.upgrade(alembic_config(conn), "head")
        yield engine
    finally:
        engine.dispose()
        with admin.begin() as conn:
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))  # only the schema this run created
        admin.dispose()


@pytest.fixture
def db_session(migrated_engine: Engine) -> Iterator[Session]:
    """A session whose changes are always rolled back."""
    with migrated_engine.connect() as connection:
        transaction = connection.begin()
        session = Session(bind=connection, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            session.close()
            transaction.rollback()
