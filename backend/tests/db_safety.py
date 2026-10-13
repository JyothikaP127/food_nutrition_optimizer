"""Guards that keep database tests away from any non-test database."""

from sqlalchemy.engine import make_url

from app.db import MalformedDatabaseUrlError, assert_well_formed_url

TEST_DATABASE_NAME = "food_intelligence_test"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class UnsafeTestDatabaseError(RuntimeError):
    pass


def validate_test_database_url(test_url: str, *other_urls: str | None) -> None:
    """Raise unless test_url is a local postgresql+psycopg URL for the dedicated test database
    and differs from every other configured database URL (app, migrations).
    Messages never echo host names, which can contain password fragments in a malformed URL."""
    try:
        assert_well_formed_url(test_url)
    except MalformedDatabaseUrlError as exc:
        raise UnsafeTestDatabaseError(f"TEST_DATABASE_URL: {exc}") from None
    url = make_url(test_url)
    if url.drivername != "postgresql+psycopg":
        raise UnsafeTestDatabaseError(f"TEST_DATABASE_URL must use postgresql+psycopg, got {url.drivername}")
    if (url.host or "") not in LOCAL_HOSTS:
        raise UnsafeTestDatabaseError("TEST_DATABASE_URL must point to localhost, 127.0.0.1 or ::1")
    if url.database != TEST_DATABASE_NAME:
        raise UnsafeTestDatabaseError(
            f"TEST_DATABASE_URL must name the database '{TEST_DATABASE_NAME}', got '{url.database}'"
        )
    for other in other_urls:
        if not other:
            continue
        o = make_url(other)
        if (o.host, o.port or 5432, o.database) == (url.host, url.port or 5432, url.database):
            raise UnsafeTestDatabaseError("TEST_DATABASE_URL must not be the same database as DATABASE_URL/MIGRATION_DATABASE_URL")
