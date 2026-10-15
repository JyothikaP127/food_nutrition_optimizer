"""Application settings, loaded from environment variables and an optional `.env` file.

Secrets (database passwords, API keys) must only ever come from the environment,
never from source code. See `.env.example` for the available variables.

Deployed environments (ENVIRONMENT=staging or production, the default) are validated at startup and refuse to
start with unsafe or missing settings: no DATABASE_URL, a database URL without TLS, DEBUG on, a wildcard or
plain-http CORS origin, TEST_DATABASE_URL present, unapproved recipe sources enabled, session cookies without
`Secure`, or no explicit https:// CSRF_TRUSTED_ORIGINS. Error messages name the
setting and the fix, never its value.
"""

import os
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import parse_qs, urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEPLOYED_ENVIRONMENTS = ("staging", "production")
# libpq sslmode values that guarantee an encrypted connection ("prefer"/"allow" silently fall back to plain text).
TLS_SSLMODES = ("require", "verify-ca", "verify-full")


def _url_sslmode(url: str) -> str | None:
    """The sslmode query parameter of a database URL (None if absent). Never raises, never returns the URL."""
    try:
        values = parse_qs(urlsplit(url).query).get("sslmode")
    except ValueError:
        return None
    return values[-1] if values else None


def _rate(value: str) -> str:
    """Validate "<count>/<second|minute|hour>"; the value is not secret, so it may appear in the message."""
    count, _, period = value.partition("/")
    if not count.isdigit() or int(count) < 1 or period not in ("second", "minute", "hour"):
        raise ValueError(f"rate limits look like '60/minute' (got {value!r})")
    return value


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

    # --- Request protection (app/security.py) -----------------------------------------------------------------
    # In-process rate limits per client, "<count>/<second|minute|hour>". Per process: NOT shared between instances.
    rate_limit_enabled: bool = True
    rate_limit_search: str = "30/minute"       # /api/recipes/search, /api/foods/search (most database work)
    rate_limit_lookup: str = "120/minute"      # /api/ingredients autocomplete, recipe/food detail and nutrition
    rate_limit_auth: str = "10/minute"         # /api/auth/* (accounts arrive in C5)
    rate_limit_default: str = "300/minute"     # every other /api path (health checks are exempt)
    # Service-wide budgets per group, shared by ALL clients and keyed on nothing a client sends. Behind Render's
    # proxies no trustworthy per-visitor address is available on the frontend path (docs/DEPLOYMENT.md), so the
    # per-client limits above can't be relied on there; these bound the total load and credential guessing instead.
    rate_limit_service_search: str = "240/minute"
    rate_limit_service_lookup: str = "1200/minute"
    rate_limit_service_auth: str = "60/minute"
    rate_limit_service_default: str = "3000/minute"
    # AI recipe generation (POST /api/ai/recipes): each call uses the Gemini free-tier quota, so it is limited much
    # more strictly than everything else. The service-wide budget is what bounds use on Render.
    rate_limit_ai: str = "5/minute"
    rate_limit_service_ai: str = "30/hour"
    # How many proxies in front of the app append to X-Forwarded-For, for the PER-CLIENT limits. 0 = use the TCP peer
    # address (local). Too high lets clients spoof their address; too low makes all users share one limit. On Render
    # no value identifies visitors (6 entries via the frontend, 3 direct; docs/DEPLOYMENT.md): the per-client limits
    # are effectively inert there, and the service-wide budgets above are what bound the load.
    trusted_proxy_hops: int = Field(default=0, ge=0, le=5)
    # TEMPORARY diagnostic (off by default): add salted, per-process fingerprints of the peer address and of each
    # client-address header to the request log, to find out which one identifies the visitor behind Render's proxies.
    # Fingerprints can't be reversed to addresses (random salt, regenerated on every start). Turn it off afterwards.
    log_client_ip_fingerprints: bool = False

    # --- External recipe providers (app/providers) -----------------------------------------------------------
    # TheMealDB (https://www.themealdb.com/api.php). "1" is its public test key, for development and educational
    # use; a publicly released app should use a supporter key. It appears in request URLs, which are never logged.
    mealdb_api_key: str = Field(default="1", pattern=r"^[A-Za-z0-9]{1,64}$")
    mealdb_timeout_seconds: float = Field(default=10.0, gt=0, le=30)
    # Gemini API (Google AI Studio key). Optional: without a key, AI generation answers 503 "not configured" and
    # everything else works. SecretStr keeps the key out of reprs, logs and error messages.
    gemini_api_key: SecretStr | None = None
    gemini_model: str = Field(default="gemini-3.5-flash-lite", pattern=r"^[a-z0-9][a-z0-9.\-]{2,63}$")
    gemini_timeout_seconds: float = Field(default=30.0, gt=0, le=120)
    max_request_body_bytes: int = Field(default=64 * 1024, ge=1024, le=10 * 1024 * 1024)
    max_url_length: int = Field(default=2048, ge=256, le=16384)

    # --- Accounts (C5; app/auth) -----------------------------------------------------------------------------
    # Absolute session lifetime. Sessions are also revocable (logout, account deletion).
    session_ttl_hours: int = Field(default=14 * 24, ge=1, le=90 * 24)
    # None = automatic: Secure when deployed (HTTPS), not Secure locally (http://localhost). Deployed + false is refused.
    session_cookie_secure: bool | None = None
    # Browser origins allowed to send state-changing requests (POST/PUT/DELETE), checked against Origin/Referer.
    # The API's own origin is always allowed. Deployed: the frontend's https:// URL, set explicitly.
    csrf_trusted_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    # --- Logging ---------------------------------------------------------------------------------------------
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: Literal["json", "text"] = "json"

    # Pantry staples: catalogue ingredient names assumed to be available, so they never count as a
    # missing ingredient in recipe search (they are reported separately). Comma-separated in the
    # environment, e.g. PANTRY_STAPLES=water,salt ; set it empty to disable. Nutrition is unaffected:
    # staple lines are calculated exactly like any other line.
    pantry_staples: Annotated[list[str], NoDecode] = ["water", "salt"]

    @field_validator("database_url", "migration_database_url", mode="before")
    @classmethod
    def use_psycopg_driver(cls, value: object) -> object:
        """Neon and most hosts hand out postgresql:// (or postgres://) URLs; the app uses the psycopg 3 driver."""
        if isinstance(value, str):
            for prefix in ("postgresql://", "postgres://"):
                if value.startswith(prefix):
                    return "postgresql+psycopg://" + value[len(prefix):]
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("csrf_trusted_origins", mode="before")
    @classmethod
    def split_csrf_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()]
        return value

    @property
    def cookie_secure(self) -> bool:
        return self.deployed if self.session_cookie_secure is None else self.session_cookie_secure

    @field_validator("pantry_staples", mode="before")
    @classmethod
    def split_staples(cls, value: object) -> object:
        if isinstance(value, str):
            value = value.split(",")
        if isinstance(value, list):
            return [" ".join(str(v).lower().split()) for v in value if str(v).strip()]
        return value

    @field_validator("rate_limit_search", "rate_limit_lookup", "rate_limit_auth", "rate_limit_default",
                     "rate_limit_service_search", "rate_limit_service_lookup", "rate_limit_service_auth",
                     "rate_limit_service_default", "rate_limit_ai", "rate_limit_service_ai")
    @classmethod
    def check_rate(cls, value: str) -> str:
        return _rate(value)

    @property
    def deployed(self) -> bool:
        return self.environment in DEPLOYED_ENVIRONMENTS

    @property
    def api_docs_enabled(self) -> bool:
        """Interactive API docs only locally: they widen the attack surface and need a looser CSP."""
        return not self.deployed

    @model_validator(mode="after")
    def validate_deployed_settings(self) -> "Settings":
        """Fail fast in staging/production. Messages name the variable and the fix, never a value."""
        if not self.deployed:
            return self
        problems = []
        if not self.database_url:
            problems.append("DATABASE_URL is required (the Neon pooled connection string)")
        for name, url in (("DATABASE_URL", self.database_url), ("MIGRATION_DATABASE_URL", self.migration_database_url)):
            if url and not url.startswith("postgresql+psycopg://"):
                problems.append(f"{name} must start with postgresql+psycopg://")
            if url and _url_sslmode(url) not in TLS_SSLMODES:
                problems.append(f"{name} must use TLS: add ?sslmode=require (or verify-full)")
        if self.debug:
            problems.append("DEBUG must be false")
        if "cors_origins" not in self.model_fields_set:
            problems.append("CORS_ORIGINS must be set explicitly (the frontend URL, or empty for a same-origin setup)")
        for origin in self.cors_origins:
            if origin == "*" or not origin.startswith("https://") or "localhost" in origin or "127.0.0.1" in origin:
                problems.append("CORS_ORIGINS may only list https:// frontend origins (no '*', http or localhost)")
                break
        if self.session_cookie_secure is False:
            problems.append("SESSION_COOKIE_SECURE must not be false (session cookies need HTTPS)")
        if "csrf_trusted_origins" not in self.model_fields_set or not self.csrf_trusted_origins:
            problems.append("CSRF_TRUSTED_ORIGINS must be set explicitly to the frontend's https:// URL")
        elif any(not o.startswith("https://") or "localhost" in o or "127.0.0.1" in o or o == "*" for o in self.csrf_trusted_origins):
            problems.append("CSRF_TRUSTED_ORIGINS may only list https:// frontend origins (no '*', http or localhost)")
        if os.environ.get("TEST_DATABASE_URL"):
            problems.append("TEST_DATABASE_URL must not be set outside local development")
        if self.log_level == "DEBUG":
            problems.append("LOG_LEVEL=DEBUG is not allowed when deployed")
        if problems:
            raise ValueError(f"Unsafe {self.environment} configuration: " + "; ".join(problems))
        return self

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
