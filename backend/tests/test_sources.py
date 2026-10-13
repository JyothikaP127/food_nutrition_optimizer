"""C6: source permission reviews, publication steps and the complete visibility boundary.

All data are TEST FIXTURES in the per-run test schema (rolled back after each test), except the migration test, which
uses its own throwaway schema.
"""

import uuid
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from alembic import command
from app.config import Settings, get_settings
from app.db import get_session
from app.main import create_app
from app.models import DataSource, Recipe, RecipeIngredient, SourcePermissionReview
from app.sources import (
    ReviewInput,
    SourceReviewError,
    approve_recipes,
    describe,
    publish_source,
    record_review,
    unpublish_source,
    validate_review,
)
from tests.conftest import alembic_config, schema_engine

TODAY = date(2026, 10, 14)
VERIFIED = ReviewInput(
    decision="verified", basis="open_licence", reviewer="Fixture reviewer", reviewed_on=TODAY,
    licence_name="Fixture licence 1.0", licence_url="https://example.org/licence",
    evidence_reference="Fixture evidence reference", attribution_requirements="Credit the fixture authors",
)
PENDING = ReviewInput(decision="pending", basis="unknown", reviewer="Fixture reviewer", reviewed_on=TODAY)
REJECTED = ReviewInput(decision="rejected", basis="unknown", reviewer="Fixture reviewer", reviewed_on=TODAY)


def make_source(db: Session, code: str, **kwargs: object) -> DataSource:
    source = DataSource(code=code, name=f"Fixture {code}", kind="recipes", license_name="fixture",
                        attribution_text=f"Fixture attribution {code}", **kwargs)
    db.add(source)
    db.flush()
    return source


def make_recipe(db: Session, source: DataSource, sid: str, status: str = "approved") -> Recipe:
    recipe = Recipe(data_source=source, source_recipe_id=sid, slug=f"fixture-{source.code}-{sid}", title=f"Fixture {sid}",
                    servings=2, publication_status=status)
    recipe.ingredients.append(RecipeIngredient(position=1, original_text="100 g Fixture", ingredient_text="Fixture",
                                               parse_status="parsed"))
    db.add(recipe)
    db.flush()
    return recipe


# --- Review rules -------------------------------------------------------------------------------------------------

def test_new_sources_are_unreviewed_and_unpublished_by_default(db_session: Session) -> None:
    source = make_source(db_session, "fresh")
    db_session.refresh(source)
    assert (source.permission_status, source.publication_status) == ("unreviewed", "pending_review")


def test_database_refuses_publishing_a_recipe_source_without_verified_permission(db_session: Session) -> None:
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            make_source(db_session, "sneaky", publication_status="approved")
    # nutrition sources (USDA) are not affected by this rule
    nutrition = DataSource(code="fx_nutrition", name="n", kind="nutrition", license_name="x", attribution_text="x",
                           publication_status="approved")
    db_session.add(nutrition)
    db_session.flush()


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"licence_name": None}, "licence_name"),
        ({"evidence_reference": "  "}, "evidence_reference"),
        ({"attribution_requirements": None}, "attribution_requirements"),
        ({"basis": "unknown"}, "basis"),
        ({"basis": "written_permission"}, "scope"),
        ({"reviewer": " "}, "reviewer"),
        ({"reviewed_on": TODAY + timedelta(days=1)}, "future"),
        ({"evidence_reference": "x" * 501}, "WHERE the evidence is kept"),
        ({"decision": "approved"}, "decision"),
    ],
)
def test_incomplete_or_invalid_reviews_are_refused(changes: dict[str, object], message: str) -> None:
    with pytest.raises(SourceReviewError, match=message):
        validate_review(ReviewInput(**{**VERIFIED.__dict__, **changes}), today=TODAY)


def test_written_permission_needs_a_scope_and_pending_reviews_can_be_minimal() -> None:
    validate_review(ReviewInput(**{**VERIFIED.__dict__, "basis": "written_permission", "scope": "All recipes, web only"}), TODAY)
    validate_review(PENDING, TODAY)


def test_reviews_are_appended_and_any_non_verified_review_unpublishes(db_session: Session) -> None:
    source = make_source(db_session, "lifecycle")
    recipe = make_recipe(db_session, source, "1", status="pending_review")
    with pytest.raises(SourceReviewError, match="record a verified review first"):
        publish_source(db_session, "lifecycle")
    with pytest.raises(SourceReviewError, match="record a verified review first"):
        approve_recipes(db_session, "lifecycle")
    record_review(db_session, "lifecycle", PENDING, TODAY)
    record_review(db_session, "lifecycle", VERIFIED, TODAY)
    publish_source(db_session, "lifecycle")
    assert approve_recipes(db_session, "lifecycle") == ["lifecycle: 1 pending recipes -> approved ('excluded' recipes are left alone)"]
    db_session.refresh(recipe)
    assert (source.publication_status, source.permission_status, recipe.publication_status) == ("approved", "verified", "approved")
    notes = record_review(db_session, "lifecycle", REJECTED, TODAY)
    assert source.publication_status == "pending_review" and source.permission_status == "rejected"
    assert any("unpublished" in n for n in notes)
    history = db_session.scalars(select(SourcePermissionReview.decision).where(SourcePermissionReview.data_source_id == source.id)
                                 .order_by(SourcePermissionReview.id)).all()
    assert history == ["pending", "verified", "rejected"]  # nothing overwritten
    assert unpublish_source(db_session, "lifecycle")[0].endswith("pending_review -> pending_review")
    assert any(line.startswith("lifecycle [recipes] publication=pending_review permission=rejected") for line in describe(db_session))


def test_excluded_recipes_stay_excluded_when_approving(db_session: Session) -> None:
    source = make_source(db_session, "mixed")
    kept = make_recipe(db_session, source, "x", status="excluded")
    record_review(db_session, "mixed", VERIFIED, TODAY)
    approve_recipes(db_session, "mixed")
    db_session.refresh(kept)
    assert kept.publication_status == "excluded"


def test_unknown_sources_and_nutrition_sources_are_refused(db_session: Session) -> None:
    with pytest.raises(SourceReviewError, match="unknown source"):
        record_review(db_session, "does-not-exist", PENDING, TODAY)
    db_session.add(DataSource(code="fx_n2", name="n", kind="nutrition", license_name="x", attribution_text="x"))
    db_session.flush()
    record_review(db_session, "fx_n2", VERIFIED, TODAY)
    with pytest.raises(SourceReviewError, match="only recipe sources"):
        publish_source(db_session, "fx_n2")


# --- Visibility boundary through every endpoint -------------------------------------------------------------------

STATES = [  # (permission, source publication, recipe publication, publicly visible?)
    ("verified", "approved", "approved", True),
    ("verified", "approved", "pending_review", False),
    ("verified", "pending_review", "approved", False),
    ("pending", "pending_review", "approved", False),
    ("unreviewed", "pending_review", "approved", False),
    ("rejected", "pending_review", "approved", False),
    ("verified", "excluded", "approved", False),
]


def client_for(db: Session, **settings: object) -> TestClient:
    s = Settings(_env_file=None, environment="test", rate_limit_enabled=False, **settings)  # type: ignore[call-arg]
    app = create_app(s)
    app.dependency_overrides[get_session] = lambda: db
    app.dependency_overrides[get_settings] = lambda: s
    return TestClient(app, headers={"Origin": "http://testserver"})


@pytest.mark.parametrize(("permission", "source_status", "recipe_status", "visible"), STATES)
def test_public_endpoints_follow_the_permission_state(db_session: Session, permission: str, source_status: str,
                                                      recipe_status: str, visible: bool) -> None:
    source = make_source(db_session, f"s{uuid.uuid4().hex[:6]}", permission_status=permission, publication_status=source_status)
    recipe = make_recipe(db_session, source, "1", status=recipe_status)
    client = client_for(db_session)
    detail = client.get(f"/api/recipes/{recipe.slug}")
    nutrition = client.get(f"/api/recipes/{recipe.slug}/nutrition")
    search = client.get("/api/recipes/search").json()
    assert (detail.status_code, nutrition.status_code) == ((200, 200) if visible else (404, 404))
    assert search["public_recipe_count"] == (1 if visible else 0)  # the only recipe in this rolled-back test
    if not visible:
        assert recipe.title not in detail.text + nutrition.text + str(search)


def test_local_evaluation_override_never_shows_rejected_sources(db_session: Session) -> None:
    pending = make_recipe(db_session, make_source(db_session, "ov_pending", permission_status="pending"), "1", "pending_review")
    rejected = make_recipe(db_session, make_source(db_session, "ov_rejected", permission_status="rejected"), "1", "pending_review")
    client = client_for(db_session, allow_unapproved_recipe_sources=True)
    assert client.get(f"/api/recipes/{pending.slug}").status_code == 200
    assert client.get(f"/api/recipes/{rejected.slug}").status_code == 404


def test_account_data_loses_access_when_permission_is_withdrawn(db_session: Session) -> None:
    source = make_source(db_session, "acct")
    record_review(db_session, "acct", VERIFIED, TODAY)
    publish_source(db_session, "acct")
    recipe = make_recipe(db_session, source, "1")
    client = client_for(db_session)
    address = f"u-{uuid.uuid4().hex[:6]}@example.org"
    client.post("/api/auth/register", json={"email": address, "password": "correct horse battery"})
    csrf = client.post("/api/auth/login", json={"email": address, "password": "correct horse battery"}).json()["csrf_token"]
    h = {"X-CSRF-Token": csrf}
    assert client.put(f"/api/me/favorites/{recipe.slug}", headers=h).status_code == 204
    assert client.put("/api/me/meal-plan/2026-10-14/lunch", json={"recipe_slug": recipe.slug}, headers=h).status_code == 200
    record_review(db_session, "acct", ReviewInput(**{**PENDING.__dict__, "reviewed_on": TODAY}), TODAY)  # withdrawn
    favorites = client.get("/api/me/favorites")
    plan = client.get("/api/me/meal-plan", params={"start": "2026-10-12", "end": "2026-10-18"})
    assert favorites.json() == [] and recipe.title not in favorites.text
    assert plan.json()[0]["recipe"] is None and plan.json()[0]["recipe_unavailable"] is True and recipe.title not in plan.text
    assert client.put(f"/api/me/favorites/{recipe.slug}", headers=h).status_code == 404
    assert client.put("/api/me/meal-plan/2026-10-15/lunch", json={"recipe_slug": recipe.slug}, headers=h).status_code == 404


def test_recipe_detail_carries_attribution_and_licence_link(db_session: Session) -> None:
    source = make_source(db_session, "attr", license_url="https://example.org/licence")
    record_review(db_session, "attr", VERIFIED, TODAY)
    publish_source(db_session, "attr")
    recipe = make_recipe(db_session, source, "1")
    recipe.source_url, recipe.attribution_text = "https://example.org/page?oldid=1", "Fixture per-recipe credit"
    db_session.flush()
    body = client_for(db_session).get(f"/api/recipes/{recipe.slug}").json()["source"]
    assert body == {"name": "Fixture attr", "url": "https://example.org/page?oldid=1", "attribution": "Fixture per-recipe credit",
                    "license": "fixture", "license_url": "https://example.org/licence"}


# --- Migration 0004 -----------------------------------------------------------------------------------------------

def test_migration_0004_fails_closed_and_round_trips(test_database_url: str) -> None:
    schema = f"test_migration_{uuid.uuid4().hex[:10]}"
    admin = create_engine(test_database_url)
    with admin.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = schema_engine(test_database_url, schema)
    try:
        with engine.begin() as conn:
            command.upgrade(alembic_config(conn), "0003")
            conn.execute(text(
                "INSERT INTO data_source (code, name, kind, license_name, attribution_text, publication_status) VALUES "
                "('old_recipes', 'x', 'recipes', 'x', 'x', 'approved'), ('old_usda', 'x', 'nutrition', 'x', 'x', 'approved')"
            ))
            command.upgrade(alembic_config(conn), "0004")
            rows = dict(conn.execute(text("SELECT code, publication_status || '/' || permission_status FROM data_source")).all())
        assert rows == {"old_recipes": "pending_review/unreviewed", "old_usda": "approved/unreviewed"}
        with engine.begin() as conn:
            command.downgrade(alembic_config(conn), "0003")
            assert "permission_status" not in {c for (c,) in conn.execute(text(
                "SELECT column_name FROM information_schema.columns WHERE table_schema = current_schema() AND table_name = 'data_source'"))}
            command.upgrade(alembic_config(conn), "head")
    finally:
        engine.dispose()
        with admin.begin() as conn:
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))  # only the schema created above
        admin.dispose()
