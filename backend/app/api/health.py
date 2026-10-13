from functools import lru_cache
from typing import Literal

from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app import __version__
from app.config import BACKEND_DIR, Settings, get_settings
from app.db import DatabaseNotConfiguredError, MalformedDatabaseUrlError, get_engine

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    environment: str


class ReadinessResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    database: Literal["ok", "not_configured", "unavailable", "not_migrated", "outdated"]
    schema_revision: str | None
    expected_revision: str


@router.get("/health", response_model=HealthResponse)
def health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Liveness check used by the frontend, tests and deployment health probes."""
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=__version__,
        environment=settings.environment,
    )


@lru_cache
def expected_schema_revision() -> str:
    """The newest Alembic revision shipped with this code."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    head = ScriptDirectory.from_config(config).get_current_head()
    if head is None:
        raise RuntimeError("No Alembic revisions found")
    return head


def get_readiness_engine() -> Engine | None:
    """FastAPI dependency (overridable in tests). None means the database isn't configured."""
    try:
        return get_engine()
    except (DatabaseNotConfiguredError, MalformedDatabaseUrlError):
        return None


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    responses={503: {"model": ReadinessResponse, "description": "Database unreachable or schema not up to date"}},
)
def readiness(response: Response, engine: Engine | None = Depends(get_readiness_engine)) -> ReadinessResponse:
    """Readiness check for deploy probes: 200 only if the database answers and its schema is at the
    expected Alembic revision. Error details (hosts, URLs, messages) are never included."""
    expected = expected_schema_revision()
    database: Literal["ok", "not_configured", "unavailable", "not_migrated", "outdated"]
    current: str | None = None
    if engine is None:
        database = "not_configured"
    else:
        try:
            with engine.connect() as conn:
                has_version_table = conn.execute(text("SELECT to_regclass('alembic_version') IS NOT NULL")).scalar_one()
                if has_version_table:
                    current = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none()
        except SQLAlchemyError:
            database = "unavailable"
        else:
            database = "ok" if current == expected else ("not_migrated" if current is None else "outdated")
    ready = database == "ok"
    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(
        status="ready" if ready else "not_ready", database=database, schema_revision=current, expected_revision=expected
    )
