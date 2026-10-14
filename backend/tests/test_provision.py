"""C7: production provisioning guards (no cloud access; URLs below are fake)."""

import contextlib

import pytest
from sqlalchemy.engine import Engine

from app.config import Settings
from app.provision import ProvisionError, check_target, inspect_database

SECRET = "VerySecret123"
DIRECT = f"postgresql+psycopg://neondb_owner:{SECRET}@ep-fake-1.ap-southeast-1.aws.neon.tech/food_intelligence?sslmode=require"


def test_a_neon_direct_tls_target_is_accepted_and_described_without_secrets() -> None:
    description = check_target(DIRECT)
    assert "ap-southeast-1" in description and "food_intelligence" in description
    assert SECRET not in description and "neondb_owner" not in description and "ep-fake-1" not in description


@pytest.mark.parametrize(
    ("url", "message"),
    [
        ("postgresql+psycopg://u:p@localhost:5432/food_intelligence?sslmode=require", "not a Neon host"),
        (DIRECT.replace("ep-fake-1", "ep-fake-1-pooler"), "POOLED"),
        (DIRECT.replace("/food_intelligence", "/neondb"), "Expected the database"),
        (DIRECT.replace("?sslmode=require", ""), "require TLS"),
        (DIRECT.replace("sslmode=require", "sslmode=prefer"), "require TLS"),
    ],
)
def test_unsafe_targets_are_refused(url: str, message: str) -> None:
    with pytest.raises(ProvisionError, match=message) as info:
        check_target(url)
    assert SECRET not in str(info.value)


def test_inspection_reports_revision_tables_and_tls(migrated_engine: Engine) -> None:
    # The per-run test schema is migrated to head; locally TLS is off, which the provisioning command would refuse.
    url = migrated_engine.url.render_as_string(hide_password=False)
    revision, tables, encrypted = inspect_database(url)
    assert encrypted is False and isinstance(tables, list)  # public schema of the test database (may be empty)


@pytest.mark.parametrize("scheme", ["postgresql://", "postgres://"])
def test_plain_postgres_urls_use_the_psycopg_driver(scheme: str) -> None:
    s = Settings(_env_file=None, environment="test", database_url=f"{scheme}u:p@h/db?sslmode=require")  # type: ignore[call-arg]
    assert s.database_url == "postgresql+psycopg://u:p@h/db?sslmode=require"


def test_migration_plan_from_empty_and_partial_databases() -> None:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    from app.config import BACKEND_DIR
    from app.provision import migration_plan

    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    script = ScriptDirectory.from_config(config)
    assert migration_plan(script, None) == ["0001", "0002", "0003", "0004"]
    assert migration_plan(script, "0002") == ["0003", "0004"]
    assert migration_plan(script, "0004") == []


@pytest.mark.parametrize(
    ("answers", "result", "expected"),
    [
        (["yes please"], 1, ("unreviewed", "pending_review")),  # anything but the exact phrase: nothing happens
        (["I ACCEPT CC BY-SA 4.0", ""], 1, ("unreviewed", "pending_review")),  # no reviewer name: nothing happens
        (["I ACCEPT CC BY-SA 4.0", "Fixture Owner"], 0, ("verified", "approved")),
    ],
)
def test_wikibooks_publication_needs_the_typed_acceptance(monkeypatch: pytest.MonkeyPatch, db_session,  # type: ignore[no-untyped-def]
                                                          answers: list[str], result: int, expected: tuple[str, str]) -> None:
    import app.provision as provision
    from app.importers import wikibooks
    from app.models import DataSource

    answers = iter(answers)  # type: ignore[assignment]
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(answers))

    class FakeEngine:  # route the command's sessions to the rolled-back test session
        def dispose(self) -> None: ...

    class SessionProxy:  # the test session, with begin() as a no-op (the test's own transaction is rolled back)
        def __getattr__(self, name: str) -> object:
            return getattr(db_session, name)

        def begin(self) -> contextlib.nullcontext[None]:
            return contextlib.nullcontext()

    class SessionCtx:
        def __init__(self, _engine: object) -> None: ...

        def __enter__(self) -> SessionProxy:
            return SessionProxy()

        def __exit__(self, *exc: object) -> None: ...

    monkeypatch.setattr("app.db.create_db_engine", lambda _url: FakeEngine())
    monkeypatch.setattr("sqlalchemy.orm.Session", SessionCtx)
    monkeypatch.setattr(wikibooks, "import_snapshot", lambda _s, _p: wikibooks.ImportReport())
    db_session.add(DataSource(**wikibooks.SOURCE_RECORD))
    db_session.flush()
    assert provision.publish_wikibooks("unused") == result
    source = db_session.query(DataSource).filter_by(code=wikibooks.SOURCE_CODE).one()
    assert (source.permission_status, source.publication_status) == expected


# --- Live TLS check (regression: Neon's server-side pg_stat_ssl can say "not encrypted" for an encrypted client) ---

def _installed_pgconn(ssl_in_use: object) -> object:
    """A stand-in with EXACTLY the installed psycopg PGconn API: calling anything it doesn't have raises."""
    from unittest import mock

    from psycopg import pq

    pgconn = mock.create_autospec(pq.PGconn, instance=True)
    pgconn.ssl_in_use = ssl_in_use
    return pgconn


def test_installed_driver_offers_the_documented_tls_api() -> None:
    from psycopg import pq

    assert hasattr(pq.PGconn, "ssl_in_use")  # PQsslInUse: what the gate relies on


@pytest.mark.parametrize(("in_use", "expected"), [(True, (True, None)), (False, (False, None))])
def test_client_tls_with_the_installed_driver_api(in_use: bool, expected: tuple[object, object]) -> None:
    from types import SimpleNamespace

    from app.provision import client_tls

    # psycopg 3.3 has no ssl_attribute(): the protocol is simply not reported, and nothing crashes
    assert client_tls(SimpleNamespace(pgconn=_installed_pgconn(in_use))) == expected


def test_protocol_is_reported_when_a_driver_offers_it_and_never_decides() -> None:
    from types import SimpleNamespace

    from app.provision import client_tls

    def failing(_name: str) -> bytes:
        raise RuntimeError("not supported")

    assert client_tls(SimpleNamespace(pgconn=SimpleNamespace(ssl_in_use=True, ssl_attribute=lambda _n: b"TLSv1.3"))) == (True, "TLSv1.3")
    assert client_tls(SimpleNamespace(pgconn=SimpleNamespace(ssl_in_use=True, ssl_attribute=failing))) == (True, None)
    assert client_tls(SimpleNamespace(pgconn=SimpleNamespace(ssl_in_use=False, ssl_attribute=lambda _n: b"TLSv1.3"))) == (False, None)


class _Broken:
    @property
    def ssl_in_use(self) -> bool:
        raise RuntimeError("connection closed")


@pytest.mark.parametrize(
    "dbapi",
    [object(),  # not a psycopg connection: no pgconn at all
     __import__("types").SimpleNamespace(pgconn=object()),  # a driver without ssl_in_use
     __import__("types").SimpleNamespace(pgconn=_Broken()),  # the attribute raises
     __import__("types").SimpleNamespace(pgconn=__import__("types").SimpleNamespace(ssl_in_use=None)),  # not a bool
     __import__("types").SimpleNamespace(pgconn=__import__("types").SimpleNamespace(ssl_in_use=1))],
)
def test_undeterminable_tls_status_is_none(dbapi: object) -> None:
    from app.provision import client_tls

    assert client_tls(dbapi) == (None, None)


@pytest.mark.parametrize(("encrypted", "expected"), [(True, 1), (False, 3), (None, 3)])
def test_provision_continues_only_over_an_encrypted_connection(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], encrypted: bool, expected: int
) -> None:
    """Encrypted: passes every check and reaches the PROVISION confirmation (answered "no" here: exit 1, nothing done).
    Not encrypted, or status unknown: refused before any prompt (exit 3). No database is contacted (stubbed)."""
    import app.provision as provision

    monkeypatch.setenv("MIGRATION_DATABASE_URL", DIRECT)
    monkeypatch.setattr(provision, "inspect_database", lambda _url: (None, [], encrypted))
    monkeypatch.setattr("builtins.input", lambda _prompt="": "no")
    assert provision.main([]) == expected
    out = capsys.readouterr()
    assert SECRET not in out.out + out.err
    if encrypted is True:
        assert "Cancelled: nothing changed." in out.out and "0001 -> 0002 -> 0003 -> 0004" in out.out
    elif encrypted is False:
        assert "The live connection is not encrypted" in out.err and "PROVISION" not in out.out
    else:  # TLS status could not be determined: fail closed, before any prompt
        assert "Could not verify that the live connection is encrypted" in out.err and "PROVISION" not in out.out


def test_sslmode_require_is_never_silently_downgraded(test_database_url: str) -> None:
    """The local test server has TLS off: with sslmode=require libpq must refuse to connect at all."""
    from app.db import create_db_engine

    engine = create_db_engine(test_database_url + ("&" if "?" in test_database_url else "?") + "sslmode=require")
    try:
        with pytest.raises(Exception, match="SSL"):
            engine.connect().close()
    finally:
        engine.dispose()


def test_a_plain_connection_is_reported_unencrypted(test_database_url: str) -> None:
    from app.db import create_db_engine
    from app.provision import client_tls

    engine = create_db_engine(test_database_url)
    try:
        with engine.connect() as conn:
            assert client_tls(conn.connection.dbapi_connection) == (False, None)
    finally:
        engine.dispose()
