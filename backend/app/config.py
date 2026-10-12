"""Application settings, loaded from environment variables and an optional `.env` file.

Secrets (database passwords, API keys) must only ever come from the environment,
never from source code. See `.env.example` for the available variables.
"""

from functools import lru_cache
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Food Intelligence API"
    environment: str = "development"  # development | staging | production
    debug: bool = False

    # Comma-separated list of browser origins allowed to call the API.
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]

    # PostgreSQL connection string. Not used until the database phase.
    database_url: str | None = None

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
