"""Application settings, loaded from environment variables and an optional `.env` file.

Secrets (database passwords, API keys) must only ever come from the environment,
never from source code. See `.env.example` for the available variables.
"""

import os
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # Absolute path, so the same .env is used whether commands run from backend/ or the repo root.
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        # Validation errors must never echo the loaded values (they include database credentials).
        hide_input_in_errors=True,
    )

    app_name: str = "Food Intelligence API"
    # Fail-safe default: an unconfigured deployment behaves as production. Local development sets
    # ENVIRONMENT=development in backend/.env (see .env.example).
    environment: Literal["development", "test", "staging", "production"] = "production"
    debug: bool = False

    # Comma-separated list of browser origins allowed to call the API.
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]

    # Connection used by the running application.
    #   Local:      postgresql+psycopg://USER:PASSWORD@localhost:5432/food_intelligence
    #   Neon/prod:  the *pooled* connection string (host contains "-pooler"), with sslmode=require
    database_url: str | None = None

    # Connection used only by Alembic migrations and bulk imports. Falls back to DATABASE_URL.
    #   Neon/prod:  the *direct* connection string (host without "-pooler"), because schema
    #               migrations need session state that PgBouncer transaction pooling doesn't keep.
    migration_database_url: str | None = None

    # Recipes from sources whose redistribution rights are not yet approved (e.g. the Mendeley
    # dataset) are hidden unless this is true. Only allowed in development and test, never in a
    # deployed environment (staging or production), because those are reachable by others.
    allow_unapproved_recipe_sources: bool = False

    # Pantry staples: catalogue ingredient names assumed to be available, so they never count as a
    # missing ingredient in recipe search (they are reported separately). Comma-separated in the
    # environment, e.g. PANTRY_STAPLES=water,salt ; set it empty to disable. Nutrition is unaffected:
    # staple lines are calculated exactly like any other line.
    pantry_staples: Annotated[list[str], NoDecode] = ["water", "salt"]

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("pantry_staples", mode="before")
    @classmethod
    def split_staples(cls, value: object) -> object:
        if isinstance(value, str):
            value = value.split(",")
        if isinstance(value, list):
            return [" ".join(str(v).lower().split()) for v in value if str(v).strip()]
        return value

    @model_validator(mode="after")
    def forbid_unapproved_sources_when_deployed(self) -> "Settings":
        if not self.allow_unapproved_recipe_sources:
            return self
        if self.environment not in ("development", "test"):
            raise ValueError("ALLOW_UNAPPROVED_RECIPE_SOURCES may only be true when ENVIRONMENT is development or test")
        if running_on_render():
            # Render sets RENDER=true in every service. Any Render deployment is reachable by others.
            raise ValueError("ALLOW_UNAPPROVED_RECIPE_SOURCES must be false on Render, whatever ENVIRONMENT says")
        return self

    @property
    def effective_migration_url(self) -> str | None:
        return self.migration_database_url or self.database_url


def running_on_render() -> bool:
    return bool(os.environ.get("RENDER", "").strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
