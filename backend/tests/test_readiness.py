"""/api/health/ready. The first two tests need no database; the rest use only the test database."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text

from app.api.health import expected_schema_revision, get_readiness_engine
from app.main import app
from tests.conftest import schema_engine


@pytest.fixture
def client() -> Iterator[TestClient]:
    yield TestClient(app)
    app.dependency_overrides.clear()


def use_engine(engine: Engine | None) -> None:
    app.dependency_overrides[get_readiness_engine] = lambda: engine


def test_not_configured_is_503(client: TestClient) -> None:
    use_engine(None)
    r = client.get("/api/health/ready")
    assert r.status_code == 503
    assert r.json() == {"status": "not_ready", "database": "not_configured", "schema_revision": None,
                        "expected_revision": expected_schema_revision()}


def test_unreachable_database_is_503_without_details(client: TestClient) -> None:
    engine = create_engine("postgresql+psycopg://nobody:secretpw@127.0.0.1:1/none", connect_args={"connect_timeout": 2})
    use_engine(engine)
    r = client.get("/api/health/ready")
    engine.dispose()
    assert r.status_code == 503 and r.json()["database"] == "unavailable"
    assert "secretpw" not in r.text and "127.0.0.1" not in r.text


def test_migrated_database_is_ready(client: TestClient, migrated_engine: Engine) -> None:
    use_engine(migrated_engine)
    r = client.get("/api/health/ready")
    assert r.status_code == 200
    assert r.json() == {"status": "ready", "database": "ok", "schema_revision": expected_schema_revision(),
                        "expected_revision": expected_schema_revision()}


@pytest.mark.parametrize(("version", "expected_state"), [(None, "not_migrated"), ("0000_old", "outdated")])
def test_unmigrated_or_outdated_schema_is_503(client: TestClient, test_database_url: str, version, expected_state) -> None:  # type: ignore[no-untyped-def]
    schema = f"test_ready_{uuid.uuid4().hex[:10]}"
    admin = create_engine(test_database_url)
    with admin.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = schema_engine(test_database_url, schema)
    try:
        if version:
            with engine.begin() as conn:
                conn.execute(text("CREATE TABLE alembic_version (version_num varchar(32) PRIMARY KEY)"))
                conn.execute(text("INSERT INTO alembic_version VALUES (:v)"), {"v": version})
        use_engine(engine)
        r = client.get("/api/health/ready")
        assert r.status_code == 503 and r.json()["database"] == expected_state
    finally:
        engine.dispose()
        with admin.begin() as conn:
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))  # only the schema created above
        admin.dispose()
