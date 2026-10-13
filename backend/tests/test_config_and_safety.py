import pytest
from pydantic import ValidationError

from app.config import Settings
from app.db import create_db_engine, driver_connect_args, is_pgbouncer_pooled_url
from app.importers.mendeley_recipes import RefusedTarget, assert_local_evaluation_target
from tests.db_safety import UnsafeTestDatabaseError, validate_test_database_url

LOCAL_APP = "postgresql+psycopg://app:pw@localhost:5432/food_intelligence"
LOCAL_TEST = "postgresql+psycopg://app:pw@localhost:5432/food_intelligence_test"
NEON_POOLED = "postgresql+psycopg://u:pw@ep-x-123-pooler.eu-central-1.aws.neon.tech/food_intelligence?sslmode=require"
NEON_DIRECT = "postgresql+psycopg://u:pw@ep-x-123.eu-central-1.aws.neon.tech/food_intelligence?sslmode=require"


def settings(**kwargs: object) -> Settings:
    """Settings without .env. ENVIRONMENT defaults to "test" here; deployed-mode tests pass it explicitly."""
    kwargs.setdefault("environment", "test")
    return Settings(_env_file=None, **kwargs)  # type: ignore[call-arg]


def production(**kwargs: object) -> Settings:
    """A minimal VALID production configuration (fake Neon URL; nothing connects to it)."""
    kwargs.setdefault("database_url", NEON_POOLED)
    kwargs.setdefault("cors_origins", "https://food-intelligence.onrender.com")
    kwargs.setdefault("csrf_trusted_origins", "https://food-intelligence.onrender.com")
    kwargs.setdefault("environment", "production")
    return settings(**kwargs)


def test_migration_url_falls_back_to_app_url() -> None:
    assert settings(database_url=LOCAL_APP).effective_migration_url == LOCAL_APP
    s = settings(database_url=NEON_POOLED, migration_database_url=NEON_DIRECT)
    assert s.effective_migration_url == NEON_DIRECT


def test_missing_environment_defaults_to_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    with pytest.raises(ValidationError) as info:
        Settings(_env_file=None)  # type: ignore[call-arg]  # unset -> production -> fails without a database URL
    assert "Unsafe production configuration" in str(info.value) and "DATABASE_URL is required" in str(info.value)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, allow_unapproved_recipe_sources=True)  # type: ignore[call-arg]


def test_override_refused_on_render_whatever_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RENDER", "true")
    for environment in ("development", "test", "production"):
        with pytest.raises(ValidationError):
            settings(environment=environment, allow_unapproved_recipe_sources=True)
    assert settings(environment="development").allow_unapproved_recipe_sources is False  # default still loads
    monkeypatch.delenv("RENDER")
    assert settings(environment="development", allow_unapproved_recipe_sources=True).allow_unapproved_recipe_sources


def test_override_errors_do_not_leak_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RENDER", "true")
    secret_url = "postgresql+psycopg://app:VerySecret123@localhost:5432/food_intelligence"
    with pytest.raises(ValidationError) as info:
        settings(environment="development", allow_unapproved_recipe_sources=True, database_url=secret_url)
    assert "VerySecret123" not in str(info.value) and "VerySecret123" not in repr(info.value)
    assert "input_value" not in str(info.value)  # no settings values echoed at all, not even truncated


def test_pantry_staples_parsing() -> None:
    assert settings().pantry_staples == ["water", "salt"]
    assert settings(pantry_staples=" Water, SALT ,, Ghee ").pantry_staples == ["water", "salt", "ghee"]
    assert settings(pantry_staples="").pantry_staples == []


def test_unapproved_sources_cannot_be_enabled_when_deployed() -> None:
    for environment in ("production", "staging"):
        with pytest.raises(ValidationError):
            settings(environment=environment, allow_unapproved_recipe_sources=True)
    assert settings(environment="test", allow_unapproved_recipe_sources=True).allow_unapproved_recipe_sources
    assert settings(environment="development", allow_unapproved_recipe_sources=True).allow_unapproved_recipe_sources


def test_pooled_url_detection_and_prepared_statements_disabled() -> None:
    assert is_pgbouncer_pooled_url(NEON_POOLED)
    assert not is_pgbouncer_pooled_url(NEON_DIRECT)
    assert not is_pgbouncer_pooled_url(LOCAL_APP)
    assert driver_connect_args(NEON_POOLED) == {"connect_timeout": 10, "prepare_threshold": None}
    assert driver_connect_args(NEON_DIRECT) == {"connect_timeout": 10}


def test_unencoded_at_sign_in_password_is_reported_without_leaking_it() -> None:
    bad = "postgresql+psycopg://app:se@cret99@localhost:5432/food_intelligence_test"
    for check in (lambda: create_db_engine(bad), lambda: validate_test_database_url(bad)):
        with pytest.raises((ValueError, UnsafeTestDatabaseError)) as info:
            check()
        assert "cret99" not in str(info.value) and "%40" in str(info.value)
    # The percent-encoded form is fine.
    validate_test_database_url("postgresql+psycopg://app:se%40cret99@localhost:5432/food_intelligence_test")


def test_engine_rejects_other_drivers() -> None:
    with pytest.raises(ValueError):
        create_db_engine("postgresql://u:p@localhost/food_intelligence")


@pytest.mark.parametrize(
    "url",
    [
        NEON_DIRECT.replace("food_intelligence", "food_intelligence_test"),  # remote host
        "postgresql+psycopg://app:pw@localhost:5432/food_intelligence",  # not the test database
        "postgresql+psycopg://app:pw@localhost:5432/other_project_test",  # another project's database
        "postgresql://app:pw@localhost:5432/food_intelligence_test",  # wrong driver
    ],
)
def test_unsafe_test_database_urls_are_rejected(url: str) -> None:
    with pytest.raises(UnsafeTestDatabaseError):
        validate_test_database_url(url, LOCAL_APP)


def test_test_database_must_differ_from_app_database() -> None:
    validate_test_database_url(LOCAL_TEST, LOCAL_APP, None)
    with pytest.raises(UnsafeTestDatabaseError):
        validate_test_database_url(LOCAL_TEST, LOCAL_TEST)


def test_unresolved_rights_importer_refuses_production_and_remote_hosts() -> None:
    assert_local_evaluation_target(settings(environment="development"), LOCAL_APP)
    with pytest.raises(RefusedTarget):
        assert_local_evaluation_target(production(), LOCAL_APP)
    with pytest.raises(RefusedTarget):
        assert_local_evaluation_target(settings(environment="development"), NEON_DIRECT)


# --- C4: fail-safe deployed configuration ---------------------------------------------------------------------------

def test_valid_production_configuration_loads() -> None:
    s = production()
    assert s.deployed and not s.api_docs_enabled and s.cors_origins == ["https://food-intelligence.onrender.com"]
    assert production(database_url=NEON_POOLED.replace("sslmode=require", "sslmode=verify-full")).deployed


@pytest.mark.parametrize("environment", ["production", "staging"])
@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"database_url": None}, "DATABASE_URL is required"),
        ({"database_url": NEON_POOLED.replace("?sslmode=require", "")}, "DATABASE_URL must use TLS"),
        ({"database_url": NEON_POOLED.replace("sslmode=require", "sslmode=prefer")}, "DATABASE_URL must use TLS"),
        ({"database_url": NEON_POOLED.replace("sslmode=require", "sslmode=disable")}, "DATABASE_URL must use TLS"),
        # (a plain postgresql:// URL is accepted and normalised to the psycopg driver; other drivers are refused)
        ({"database_url": NEON_POOLED.replace("postgresql+psycopg", "mysql+pymysql")}, "must start with postgresql+psycopg://"),
        ({"migration_database_url": NEON_DIRECT.replace("?sslmode=require", "")}, "MIGRATION_DATABASE_URL must use TLS"),
        ({"debug": True}, "DEBUG must be false"),
        ({"cors_origins": "*"}, "CORS_ORIGINS may only list https://"),
        ({"cors_origins": "http://localhost:5173"}, "CORS_ORIGINS may only list https://"),
        ({"log_level": "DEBUG"}, "LOG_LEVEL=DEBUG"),
        ({"session_cookie_secure": False}, "SESSION_COOKIE_SECURE must not be false"),
        ({"csrf_trusted_origins": "http://food.example"}, "CSRF_TRUSTED_ORIGINS may only list https://"),
        ({"csrf_trusted_origins": "*"}, "CSRF_TRUSTED_ORIGINS may only list https://"),
        ({"csrf_trusted_origins": ""}, "CSRF_TRUSTED_ORIGINS must be set explicitly"),
    ],
)
def test_unsafe_deployed_configuration_is_refused(environment: str, overrides: dict[str, object], message: str) -> None:
    with pytest.raises(ValidationError) as info:
        production(environment=environment, **overrides)
    assert message in str(info.value) and "pw@" not in str(info.value) and "neon.tech" not in str(info.value)


def test_cors_must_be_explicit_when_deployed() -> None:
    with pytest.raises(ValidationError, match="CORS_ORIGINS must be set explicitly"):
        Settings(_env_file=None, environment="production", database_url=NEON_POOLED)  # type: ignore[call-arg]


def test_test_database_url_is_refused_when_deployed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_DATABASE_URL", LOCAL_TEST)
    with pytest.raises(ValidationError, match="TEST_DATABASE_URL must not be set"):
        production()
    assert settings(environment="development").environment == "development"  # fine locally


def test_development_and_test_do_not_require_tls() -> None:
    for environment in ("development", "test"):
        assert settings(environment=environment, database_url=LOCAL_APP, debug=True).database_url == LOCAL_APP


@pytest.mark.parametrize("environment", ["development", "test", "staging", "production"])
def test_unapproved_sources_refused_on_render_in_every_environment(environment: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RENDER", "true")
    with pytest.raises(ValidationError):
        production(environment=environment, allow_unapproved_recipe_sources=True)


def test_unsafe_configuration_errors_name_settings_not_values() -> None:
    secret = "postgresql+psycopg://app:VerySecret123@ep-secret-host.neon.tech/x"  # no TLS
    with pytest.raises(ValidationError) as info:
        production(database_url=secret, migration_database_url=secret, debug=True)
    text = str(info.value) + repr(info.value)
    assert "VerySecret123" not in text and "ep-secret-host" not in text and "input_value" not in text
    assert "DATABASE_URL must use TLS" in text and "DEBUG must be false" in text  # all problems reported at once


def test_csrf_origins_must_be_explicit_and_cookies_secure_when_deployed() -> None:
    with pytest.raises(ValidationError, match="CSRF_TRUSTED_ORIGINS must be set explicitly"):
        Settings(_env_file=None, environment="production", database_url=NEON_POOLED, cors_origins="")  # type: ignore[call-arg]
    assert production().cookie_secure is True and settings(environment="development").cookie_secure is False
