"""Provision the PRODUCTION database (Neon): migrations, USDA data and the ingredient catalogue. Recipes are NOT imported.

Run it yourself, from backend/ on your own machine:
    .\\.venv\\Scripts\\python -m app.provision              # schema, USDA data, ingredient catalogue
    .\\.venv\\Scripts\\python -m app.provision wikibooks    # optional: publish the reviewed Wikibooks recipes, ONLY
                                                          # after you type the CC BY-SA 4.0 acceptance it asks for

It asks for the Neon DIRECT connection string with hidden input (or reads MIGRATION_DATABASE_URL from this shell's
environment), never prints it, and refuses to continue unless every safety check passes:
  * the host is a Neon host and NOT the pooled endpoint (migrations need the direct one);
  * the database is named food_intelligence;
  * TLS is required in the URL (sslmode=require / verify-full) AND the live connection is encrypted, as reported by
    libpq for OUR client connection (PQsslInUse). The server-side view (pg_stat_ssl) is not used for this: on Neon
    the Postgres process sees Neon's internal proxy hop, which can report ssl = false while the client connection
    is TLS-encrypted;
  * the database is empty, or already at a known revision of this project (nothing unexpected that could be damaged).
It then prints the migration plan and asks you to type PROVISION before changing anything. Every step is additive
and idempotent: Alembic only upgrades, the importers upsert, nothing is dropped or reset.
"""

import getpass
import os
import sys

from sqlalchemy import text
from sqlalchemy.engine import make_url

EXPECTED_DATABASE = "food_intelligence"
TLS_MODES = ("require", "verify-ca", "verify-full")


class ProvisionError(RuntimeError):
    pass


def check_target(url: str) -> str:
    """Validate the URL without revealing it. Returns a safe description of the target."""
    parsed = make_url(url)
    host = parsed.host or ""
    if parsed.drivername != "postgresql+psycopg":
        raise ProvisionError("Expected a postgresql:// connection string")
    if not host.endswith(".neon.tech"):
        raise ProvisionError("This is not a Neon host: refusing (the local databases are never provisioned this way)")
    if "-pooler" in host:
        raise ProvisionError("This is the POOLED endpoint. Use the DIRECT connection string (host without -pooler)")
    if parsed.database != EXPECTED_DATABASE:
        raise ProvisionError(f"Expected the database {EXPECTED_DATABASE!r}, got {parsed.database!r}")
    if parsed.query.get("sslmode") not in TLS_MODES:
        raise ProvisionError("The connection string must require TLS (?sslmode=require)")
    region = host.split(".")[1] if host.count(".") >= 3 else "?"
    return f"Neon direct endpoint in {region}, database {parsed.database}, TLS required"


def client_tls(dbapi_connection: object) -> tuple[bool | None, str | None]:
    """Is TLS in use on THIS client connection? Returns (True/False, or None if it can't be determined; protocol).

    Uses psycopg's documented `PGconn.ssl_in_use` (libpq PQsslInUse), which both psycopg 3 implementations provide.
    The protocol version is optional: psycopg 3.3's PGconn has no wrapper for PQsslAttribute, so it is read only if a
    future driver offers one. Anything unexpected returns None, which the caller treats as "not verified" (refused).
    """
    try:
        pgconn = dbapi_connection.pgconn  # type: ignore[attr-defined]  # psycopg 3 Connection
        in_use = pgconn.ssl_in_use
    except Exception:  # not a psycopg 3 connection, closed, or a driver without the attribute
        return None, None
    if not isinstance(in_use, bool):
        return None, None
    if not in_use:
        return False, None
    protocol = None
    reader = getattr(pgconn, "ssl_attribute", None)
    if callable(reader):
        try:
            value = reader("protocol")
            protocol = value.decode() if isinstance(value, bytes) else value
        except Exception:
            protocol = None  # informational only; never affects the decision
    return True, protocol


def inspect_database(url: str) -> tuple[str | None, list[str], bool | None]:
    """(current Alembic revision, existing tables in the public schema, connection encrypted?)"""
    from app.db import create_db_engine

    engine = create_db_engine(url)
    try:
        with engine.connect() as conn:
            encrypted, protocol = client_tls(conn.connection.dbapi_connection)
            if encrypted is True:
                print(f"Client connection: TLS in use ({protocol or 'protocol version not reported by this driver'})")
            tables = list(conn.execute(text(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename")).scalars())
            revision = conn.execute(text("SELECT version_num FROM alembic_version")).scalar() if "alembic_version" in tables else None
    finally:
        engine.dispose()
    return revision, tables, encrypted


def migration_plan(script: object, current: str | None) -> list[str]:
    """Revisions to apply, oldest first, from `current` (None = empty database) to head."""
    head = script.get_current_head()  # type: ignore[attr-defined]
    if current == head:
        return []
    return [r.revision for r in reversed(list(script.iterate_revisions(head, current or "base")))]  # type: ignore[attr-defined]


WIKIBOOKS_ACCEPTANCE = "I ACCEPT CC BY-SA 4.0"
WIKIBOOKS_TERMS = """Publishing the Wikibooks recipes means the project accepts the CC BY-SA 4.0 obligations for them:
  * Attribution: every recipe page credits the Wikibooks contributors with the title, a link to the exact revision
    used, a link to the page history (the authors) and the licence name with a link (already implemented).
  * Changes indicated: every recipe states what was changed (extracted lists, removed markup/images/links, parsed
    quantities) (already implemented).
  * Share-alike: the adapted recipe text is offered under CC BY-SA 4.0 or later; it may not be restricted further.
  * Only the 25 pages that passed the provenance review are published. The 3 pages with text moved from Wikipedia
    or elsewhere stay unpublished; images are never used.
  * Text only: the licence covers the page text; media files have their own licences and are not imported."""


def publish_wikibooks(url: str) -> int:
    """Import the pinned Wikibooks snapshot into production and, ONLY after the owner types the acceptance, record a
    verified permission review, publish the source and approve its pending recipes."""
    from datetime import date

    from sqlalchemy.orm import Session

    from app.db import create_db_engine
    from app.importers.wikibooks import DEFAULT_SNAPSHOT, SOURCE_CODE, import_snapshot
    from app.sources import ReviewInput, approve_recipes, publish_source, record_review

    engine = create_db_engine(url)
    try:
        with Session(engine) as session, session.begin():
            report = import_snapshot(session, DEFAULT_SNAPSHOT)
            print(f"Wikibooks: imported {len(report.imported)}, unchanged {len(report.unchanged)}, skipped {len(report.skipped)} "
                  "(all pending review; nothing is visible yet).")
        print(WIKIBOOKS_TERMS)
        if input(f'Type "{WIKIBOOKS_ACCEPTANCE}" to accept and publish, or anything else to stop: ').strip() != WIKIBOOKS_ACCEPTANCE:
            print("Not accepted: the recipes stay pending and hidden.")
            return 1
        reviewer = input("Your name (recorded as the reviewer): ").strip()
        if not reviewer:
            print("No reviewer name: nothing published.")
            return 1
        with Session(engine) as session, session.begin():
            notes = record_review(session, SOURCE_CODE, ReviewInput(
                decision="verified", basis="open_licence", reviewer=reviewer, reviewed_on=date.today(),
                licence_name="CC BY-SA 4.0", licence_url="https://creativecommons.org/licenses/by-sa/4.0/",
                evidence_reference=("Wikibooks:Copyrights, Wikimedia Terms of Use s.7 and the Wikibooks API rightsinfo, "
                                    "checked 2026-10-14 (docs/DATA_SOURCES.md s.3); obligations accepted by the owner."),
                scope="Text of the 25 Cookbook pages in snapshot indian-v1 that passed provenance review; media not imported.",
                attribution_requirements=("Per recipe: title, revision permalink, page-history link (authors), licence name "
                                          "and link, note of changes."),
                restrictions="Adapted text offered under CC BY-SA 4.0 or later.",
            ))
            notes += publish_source(session, SOURCE_CODE) + approve_recipes(session, SOURCE_CODE)
        print("\n".join(notes))
    finally:
        engine.dispose()
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    command = args[0] if args and not args[0].startswith("-") else "database"
    if command not in ("database", "wikibooks"):
        print("Usage: python -m app.provision [database|wikibooks]", file=sys.stderr)
        return 2
    url = os.environ.get("MIGRATION_DATABASE_URL") or getpass.getpass("Neon DIRECT connection string (hidden): ").strip()
    if url.startswith(("postgresql://", "postgres://")):
        url = "postgresql+psycopg://" + url.split("://", 1)[1]
    os.environ["MIGRATION_DATABASE_URL"] = url  # this process only: Alembic and the importers read it from here
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    from app.config import BACKEND_DIR, get_settings

    get_settings.cache_clear()
    try:
        print("Target:", check_target(url))
        revision, tables, encrypted = inspect_database(url)
        if encrypted is None:
            raise ProvisionError("Could not verify that the live connection is encrypted: refusing")
        if encrypted is not True:
            raise ProvisionError("The live connection is not encrypted: refusing")
        config = Config(str(BACKEND_DIR / "alembic.ini"))
        config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        script = ScriptDirectory.from_config(config)
        head = script.get_current_head()
        known = {rev.revision for rev in script.walk_revisions()}
        if command == "wikibooks" and revision != head:
            raise ProvisionError("Provision the database first (python -m app.provision)")
        if tables and revision is None:
            raise ProvisionError(f"The database has tables but no Alembic revision ({len(tables)} tables): not ours, refusing")
        if revision is not None and revision not in known:
            raise ProvisionError(f"Unknown revision {revision!r}: refusing")
        steps = migration_plan(script, revision)
        print(f"Connection encrypted: yes. Current revision: {revision or 'none (empty database)'}; head: {head}")
        print(f"Existing tables: {len(tables)}. Migration plan: {' -> '.join(steps) if steps else 'already at head'}")
        print("Then: USDA FoodData Central import (checksum-verified, upsert) and the ingredient catalogue (upsert).")
        print("Recipes are NOT imported. Nothing is dropped, truncated or reset.")
    except ProvisionError as exc:
        print(f"Refused: {exc}", file=sys.stderr)
        return 3
    if command == "wikibooks":
        return publish_wikibooks(url)
    if "--yes" not in args and input("Type PROVISION to continue: ").strip() != "PROVISION":
        print("Cancelled: nothing changed.")
        return 1

    from alembic import command
    from app.importers import fdc, ingredients

    command.upgrade(config, "head")
    print("Migrations: done.")
    if fdc.main([]) != 0:
        print("USDA import failed: stopping (re-running is safe).", file=sys.stderr)
        return 4
    if ingredients.main() != 0:
        print("Catalogue load failed: stopping (re-running is safe).", file=sys.stderr)
        return 4

    from app.db import create_db_engine
    from tests.verify_golden_records import check

    engine = create_db_engine(url)
    try:
        with engine.connect() as conn:
            counts = {t: conn.execute(text(f"SELECT count(*) FROM {t}")).scalar() for t in (  # noqa: S608 (fixed names)
                "food", "food_nutrient", "food_portion", "ingredient", "ingredient_alias", "recipe", "user_account")}
            counts["verified_mappings"] = conn.execute(text(
                "SELECT count(*) FROM ingredient_food_mapping WHERE status = 'verified'")).scalar()
            revision = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    finally:
        engine.dispose()
    print(f"Revision: {revision}. Counts: {counts}")
    mismatches = check(url)
    print("Golden records:", "all 12 match" if not mismatches else f"{mismatches} MISMATCH(ES)")
    return 0 if not mismatches else 5


if __name__ == "__main__":
    raise SystemExit(main())
