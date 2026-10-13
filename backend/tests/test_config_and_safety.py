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
    return Settings(_env_file=None, **kwargs)  # type: ignore[call-arg]


def test_migration_url_falls_back_to_app_url() -> None:
    assert settings(database_url=LOCAL_APP).effective_migration_url == LOCAL_APP
    s = settings(database_url=NEON_POOLED, migration_database_url=NEON_DIRECT)
    assert s.effective_migration_url == NEON_DIRECT


def test_missing_environment_defaults_to_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    assert settings().environment == "production"
    with pytest.raises(ValidationError):
        settings(allow_unapproved_recipe_sources=True)  # unset environment -> production -> refused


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
        assert_local_evaluation_target(settings(environment="production"), LOCAL_APP)
    with pytest.raises(RefusedTarget):
        assert_local_evaluation_target(settings(environment="development"), NEON_DIRECT)
