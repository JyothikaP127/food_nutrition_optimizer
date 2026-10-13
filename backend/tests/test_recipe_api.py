"""Phase 3 API tests: search/ranking, filters, visibility, detail, nutrition, foods, validation.

All data here are TEST FIXTURES inside the per-run test schema (rolled back after each test).
"""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_session
from app.importers.fdc import DatasetSpec, import_dataset, sha256_of
from app.importers.ingredients import load_catalog
from app.ingredient_catalog import SR, CatalogEntry, FdcRef
from app.main import app
from app.models import Cuisine, DataSource, DietTag, Recipe, RecipeDietTag, RecipeIngredient
from app.recipes.linking import candidate_terms, link_recipe_ingredients
from app.recipes.parsing import parse_ingredient_line
from app.reference_data import units_by_code
from tests.fdc_fixture import build_fdc_zip

CATALOG = (
    CatalogEntry("alpha", ("alpha alias",), FdcRef(SR, "900001", "FIXTURE food with energy 1008"), "fixture"),
    CatalogEntry("beta", (), FdcRef(SR, "900002", "FIXTURE food missing energy"), "fixture"),
    CatalogEntry("gamma", (), None, "fixture: unresolved"),
    CatalogEntry("water", (), None, "fixture staple"),
    CatalogEntry("salt", (), None, "fixture staple"),
)


def _source(session: Session, code: str, status: str) -> DataSource:
    s = DataSource(code=code, name=f"Fixture source {code}", kind="recipes", license_name="fixture licence",
                   attribution_text=f"Fixture attribution {code}", publication_status=status,
                   permission_status="verified" if status == "approved" else "unreviewed")
    session.add(s)
    session.flush()
    return s


def _recipe(session: Session, source: DataSource, sid: str, lines: list[str], *, status: str = "approved",
            servings: int | None = 2, total: int | None = 30, cuisine: Cuisine | None = None) -> Recipe:
    units = units_by_code(session)
    r = Recipe(data_source=source, source_recipe_id=sid, slug=f"fixture-{sid}", title=f"Fixture recipe {sid}",
               servings=servings, total_minutes=total, publication_status=status, cuisine=cuisine)
    for pos, text in enumerate(lines, start=1):
        p = parse_ingredient_line(text)
        r.ingredients.append(RecipeIngredient(
            position=pos, original_text=p.original_text, quantity=p.quantity, quantity_max=p.quantity_max,
            unit_text=p.unit_text, unit=units.get(p.unit_code) if p.unit_code else None, ingredient_text=p.name,
            preparation=p.preparation, is_optional=p.is_optional, parse_status=p.parse_status,
            grams=p.grams, grams_method="mass_unit" if p.grams is not None else None,
        ))
    session.add(r)
    session.flush()
    return r


@pytest.fixture
def world(db_session: Session, tmp_path) -> dict[str, Recipe]:  # type: ignore[no-untyped-def]
    path = build_fdc_zip(tmp_path / "fixture.zip")
    import_dataset(db_session, DatasetSpec("sr_legacy", SR, "sr_legacy_food", "fixture-1", "fixture.zip", sha256_of(path)), path)
    load_catalog(db_session, CATALOG)
    public, pending = _source(db_session, "fixture_public", "approved"), _source(db_session, "fixture_pending", "pending_review")
    indian = Cuisine(name="Fixture Indian")
    south = Cuisine(name="Fixture South", parent=indian)
    db_session.add_all([indian, south])
    recipes = {
        "r1": _recipe(db_session, public, "r1", ["200 g Alpha", "1 cup Beta", "Gamma - to taste", "2 Mystery"], cuisine=south),
        "r2": _recipe(db_session, public, "r2", ["1 cup Alpha", "100 g Beta"], servings=None, total=90),
        "r3": _recipe(db_session, pending, "r3", ["100 g Alpha"]),
        "r4": _recipe(db_session, public, "r4", ["100 g Alpha"], status="excluded"),
        "r5": _recipe(db_session, public, "r5", ["50 g Alpha", "Alpha alias - optional"], servings=1),
    }
    veg = DietTag(code="vegetarian", name="Vegetarian")
    db_session.add(veg)
    db_session.flush()
    db_session.add(RecipeDietTag(recipe_id=recipes["r1"].id, diet_tag_id=veg.id, basis="source"))
    link_recipe_ingredients(db_session)
    db_session.flush()
    return recipes


@pytest.fixture
def client(db_session: Session) -> Iterator[TestClient]:
    app.dependency_overrides[get_session] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, environment="test")  # type: ignore[call-arg]
    yield TestClient(app)
    app.dependency_overrides.clear()


def search(client: TestClient, **params) -> dict:  # type: ignore[no-untyped-def,type-arg]
    r = client.get("/api/recipes/search", params=params)
    assert r.status_code == 200, r.text
    return r.json()


# --- linking -----------------------------------------------------------------------------------------

def test_candidate_terms_try_parenthetical_forms() -> None:
    assert candidate_terms("Toor Dal (Split Pigeon Pea)") == ["toor dal (split pigeon pea)", "toor dal", "split pigeon pea"]


def test_linking_is_exact_and_keeps_existing_links(db_session: Session, world: dict[str, Recipe]) -> None:
    r1 = world["r1"]
    linked = {ln.ingredient_text: (ln.ingredient.name if ln.ingredient else None) for ln in r1.ingredients}
    assert linked == {"Alpha": "alpha", "Beta": "beta", "Gamma": "gamma", "Mystery": None}
    assert link_recipe_ingredients(db_session) == (0, 1)  # only "Mystery" left; nothing re-linked


# --- search, ranking, visibility ------------------------------------------------------------------

def test_search_ranks_by_missing_then_coverage_and_hides_unpublished(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    body = search(client, ingredient=["alpha", "unknown thing"])
    assert body["unrecognized_terms"] == ["unknown thing"] and body["query_ingredients"] == ["alpha"]
    slugs = [r["slug"] for r in body["results"]]
    assert slugs == ["fixture-r5", "fixture-r2", "fixture-r1"]  # r3 (pending source) and r4 (excluded) never appear
    r1 = body["results"][2]
    assert r1["matched_ingredients"] == ["alpha"] and r1["missing_ingredients"] == ["beta", "gamma"]
    assert r1["unrecognized_lines"] == 1 and r1["coverage"] == pytest.approx(1 / 3, abs=0.001)
    assert body["results"][0]["missing_ingredients"] == []  # optional line in r5 doesn't count as missing
    assert body["public_recipe_count"] == 3


def test_regional_alias_resolves(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    assert search(client, ingredient=["Alpha Alias"])["query_ingredients"] == ["alpha alias"]


def test_no_ingredients_returns_nothing(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    body = search(client)
    assert body["total"] == 0 and body["results"] == []


def test_filters(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    assert [r["slug"] for r in search(client, ingredient="alpha", cuisine="Fixture Indian")["results"]] == ["fixture-r1"]
    assert "fixture-r2" not in [r["slug"] for r in search(client, ingredient="alpha", max_minutes=60)["results"]]
    assert [r["slug"] for r in search(client, ingredient="alpha", diet="vegetarian")["results"]] == ["fixture-r1"]
    options = client.get("/api/recipes/filters").json()
    assert {c["value"] for c in options["cuisines"]} == {"Fixture South"}  # only cuisines of visible recipes
    assert [d["value"] for d in options["diets"]] == ["vegetarian"]


def test_unapproved_content_visible_only_with_local_flag(db_session: Session, world) -> None:  # type: ignore[no-untyped-def]
    app.dependency_overrides[get_session] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, environment="development",  # type: ignore[call-arg]
                                                              allow_unapproved_recipe_sources=True)
    try:
        c = TestClient(app)
        slugs = {r["slug"] for r in c.get("/api/recipes/search", params={"ingredient": "alpha"}).json()["results"]}
        assert "fixture-r3" in slugs and "fixture-r4" not in slugs  # excluded is never shown
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize("slug", ["fixture-r3", "fixture-r4", "does-not-exist"])
def test_unpublished_or_unknown_recipes_are_404(client: TestClient, world, slug: str) -> None:  # type: ignore[no-untyped-def]
    assert client.get(f"/api/recipes/{slug}").status_code == 404
    assert client.get(f"/api/recipes/{slug}/nutrition").status_code == 404


def test_detail_includes_attribution_and_lines(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    d = client.get("/api/recipes/fixture-r1").json()
    assert d["source"]["attribution"] == "Fixture attribution fixture_public" and d["cuisine"] == "Fixture South"
    assert [ln["text"] for ln in d["ingredients"]] == ["200 g Alpha", "1 cup Beta", "Gamma - to taste", "2 Mystery"]
    assert d["ingredients"][3]["ingredient"] is None and d["diet_tags"] == ["Vegetarian"]


# --- nutrition ----------------------------------------------------------------------------------------

def _nutrients(body: dict) -> dict[str, dict]:  # type: ignore[type-arg]
    return {n["key"]: n for n in body["nutrients"]}


def test_nutrition_never_treats_missing_as_zero(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    body = client.get("/api/recipes/fixture-r1/nutrition").json()
    n = _nutrients(body)
    # Alpha 200 g x 123 kcal/100 g = 246; Beta has no energy, Gamma has no food, Mystery is unrecognised -> partial
    assert n["energy_kcal"]["total"] == 246 and n["energy_kcal"]["per_serving"] == 123
    assert n["energy_kcal"]["status"] == "partial" and n["energy_kcal"]["coverage"] == 0.25
    # Fat only from Beta: 1 cup = 30 g / 2 = 15 g x 7.12345678 / 100 -> estimated household-measure conversion
    assert n["fat_g"]["total"] == 1.1 and n["fat_g"]["estimated"] is True
    assert n["carbohydrate_g"]["total"] == 0.0  # negative carbohydrate-by-difference treated as 0
    reasons = {ln["text"]: ln["status"] for ln in body["lines"]}
    assert reasons == {"200 g Alpha": "ok", "1 cup Beta": "ok", "Gamma - to taste": "no_verified_food",
                       "2 Mystery": "unrecognized_ingredient"}
    assert any("estimates" in note for note in body["notes"])


def test_nutrition_scales_with_servings(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    n = _nutrients(client.get("/api/recipes/fixture-r1/nutrition", params={"servings": 4}).json())
    assert n["energy_kcal"]["total"] == 492 and n["energy_kcal"]["per_serving"] == 123


def test_complete_status_and_unknown_servings(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    r5 = _nutrients(client.get("/api/recipes/fixture-r5/nutrition").json())
    assert r5["energy_kcal"]["status"] == "complete" and r5["energy_kcal"]["total"] == 62  # optional line ignored
    r2 = client.get("/api/recipes/fixture-r2/nutrition", params={"servings": 3}).json()
    assert r2["servings"] is None and all(n["per_serving"] is None for n in r2["nutrients"])
    # "1 cup Alpha": FDC portion "cup, chopped" = 91 g, so it's converted, but only as an estimate
    assert _nutrients(r2)["energy_kcal"]["estimated"] is True


# --- foods and ingredients ------------------------------------------------------------------------------

def test_ingredient_suggestions_use_aliases(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    body = client.get("/api/ingredients", params={"q": "alpha a"}).json()
    assert body == [{"name": "alpha", "matched_term": "alpha alias", "has_verified_nutrition": True}]
    assert client.get("/api/ingredients", params={"q": "gam"}).json()[0]["has_verified_nutrition"] is False


def test_food_search_and_nutrition(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    foods = client.get("/api/foods/search", params={"q": "fixture energy"}).json()
    assert [f["description"] for f in foods] == ["FIXTURE food missing energy", "FIXTURE food with energy 1008"]  # shortest first
    body = client.get(f"/api/foods/{foods[1]['id']}/nutrition", params={"grams": 50}).json()
    n = _nutrients(body)
    assert n["energy_kcal"]["total"] == 62 and n["fat_g"]["status"] == "unavailable" and n["fat_g"]["total"] is None
    assert body["energy_method"] == "energy_kcal" and "FoodData Central" in body["citation"]
    assert client.get("/api/foods/999999999/nutrition").status_code == 404


@pytest.mark.parametrize(
    "params",
    [
        {"ingredient": [f"item {i}" for i in range(21)]},  # too many
        {"ingredient": "x" * 81},  # too long
        {"ingredient": "alpha", "limit": 0},
        {"ingredient": "alpha", "max_minutes": 0},
    ],
)
def test_search_validation(client: TestClient, world, params) -> None:  # type: ignore[no-untyped-def]
    assert client.get("/api/recipes/search", params=params).status_code == 422


def test_nutrition_servings_validation(client: TestClient, world) -> None:  # type: ignore[no-untyped-def]
    assert client.get("/api/recipes/fixture-r1/nutrition", params={"servings": 0}).status_code == 422


def test_more_matched_ingredients_rank_above_fewer_when_nothing_is_missing(client: TestClient, db_session: Session, world) -> None:  # type: ignore[no-untyped-def]
    public = world["r1"].data_source
    _recipe(db_session, public, "r6", ["10 g Alpha", "10 g Beta"])
    link_recipe_ingredients(db_session)
    body = search(client, ingredient=["alpha", "beta"])
    order = [r["slug"] for r in body["results"]]
    assert order[:2] == ["fixture-r2", "fixture-r6"]  # tie (0 missing, 2 matched, 0 unrecognized) -> title order
    assert order.index("fixture-r5") == 2  # 0 missing but only 1 matched: ranks below both


# --- C1 regressions: optional lines, pantry staples, diet bounds --------------------------------------

def _use_settings(db_session: Session, **kwargs: object) -> TestClient:
    app.dependency_overrides[get_session] = lambda: db_session
    kwargs.setdefault("environment", "test")
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, **kwargs)  # type: ignore[call-arg]
    return TestClient(app)


def test_optional_line_alone_never_qualifies_a_recipe(client: TestClient, db_session: Session, world) -> None:  # type: ignore[no-untyped-def]
    public = world["r1"].data_source
    _recipe(db_session, public, "r8", ["10 g Beta", "Alpha alias - optional"])  # alpha appears ONLY as optional
    link_recipe_ingredients(db_session)
    body = search(client, ingredient="alpha")
    slugs = [r["slug"] for r in body["results"]]
    assert "fixture-r8" not in slugs
    assert "fixture-r5" in slugs  # r5 has alpha as a REQUIRED line, so it still qualifies
    assert all(r["matched_ingredients"] for r in body["results"])  # never a result with zero matches


def test_pantry_staples_are_never_missing(client: TestClient, db_session: Session, world) -> None:  # type: ignore[no-untyped-def]
    public = world["r1"].data_source
    _recipe(db_session, public, "r9", ["100 g Alpha", "1 cup Water", "Salt - to taste"])
    link_recipe_ingredients(db_session)
    r9 = next(r for r in search(client, ingredient="alpha")["results"] if r["slug"] == "fixture-r9")
    assert r9["missing_ingredients"] == [] and r9["matched_ingredients"] == ["alpha"]
    assert r9["assumed_staples"] == ["salt", "water"]


def test_pantry_staples_are_configurable(db_session: Session, world) -> None:  # type: ignore[no-untyped-def]
    public = world["r1"].data_source
    _recipe(db_session, public, "r9", ["100 g Alpha", "1 cup Water", "Salt - to taste"])
    link_recipe_ingredients(db_session)
    try:
        c = _use_settings(db_session, pantry_staples=[])
        r9 = next(r for r in c.get("/api/recipes/search", params={"ingredient": "alpha"}).json()["results"]
                  if r["slug"] == "fixture-r9")
        assert r9["missing_ingredients"] == ["salt", "water"] and r9["assumed_staples"] == []
    finally:
        app.dependency_overrides.clear()


def test_a_staple_alone_does_not_qualify_recipes(client: TestClient, db_session: Session, world) -> None:  # type: ignore[no-untyped-def]
    _recipe(db_session, world["r1"].data_source, "r9", ["100 g Alpha", "1 cup Water", "Salt - to taste"])
    link_recipe_ingredients(db_session)
    body = search(client, ingredient=["salt", "water"])
    assert body["query_ingredients"] == ["salt", "water"] and body["total"] == 0


def test_pantry_staples_do_not_change_nutrition(db_session: Session, world) -> None:  # type: ignore[no-untyped-def]
    _recipe(db_session, world["r1"].data_source, "r9", ["100 g Alpha", "1 cup Water", "Salt - to taste"])
    link_recipe_ingredients(db_session)
    try:
        with_staples = _use_settings(db_session).get("/api/recipes/fixture-r9/nutrition").json()
        without = _use_settings(db_session, pantry_staples=[]).get("/api/recipes/fixture-r9/nutrition").json()
    finally:
        app.dependency_overrides.clear()
    assert with_staples == without  # the staple rule only affects search, never nutrition
    lines = {ln["text"]: ln["status"] for ln in with_staples["lines"]}
    assert lines["1 cup Water"] == "no_verified_food" and lines["Salt - to taste"] == "no_verified_food"
    energy = next(n for n in with_staples["nutrients"] if n["key"] == "energy_kcal")
    assert energy["status"] == "partial"  # staple lines are still considered, not silently dropped


@pytest.mark.parametrize(
    ("diets", "status"),
    [
        (["d" * 40] * 10, 200),  # at the limits
        (["vegetarian"] * 11, 422),  # too many values
        (["d" * 41], 422),  # value too long
    ],
)
def test_diet_filter_bounds(client: TestClient, world, diets: list[str], status: int) -> None:  # type: ignore[no-untyped-def]
    assert client.get("/api/recipes/search", params={"ingredient": "alpha", "diet": diets}).status_code == status


def test_nutrition_reports_volume_scaled_lines(client: TestClient, world, db_session: Session) -> None:  # type: ignore[no-untyped-def]
    _recipe(db_session, world["r1"].data_source, "r6", ["2 tbsp Alpha"], servings=1)
    link_recipe_ingredients(db_session)
    response = client.get("/api/recipes/fixture-r6/nutrition")
    assert response.status_code == 200
    line = response.json()["lines"][0]
    # Alpha's only volume portion is "cup, chopped" = 91 g, so 2 tbsp = 2/16 cup = 11.375 g (shown rounded to 0.1 g)
    assert line["grams_method"] == "fdc_portion_scaled" and line["grams"] == 11.4
    assert line["basis"].startswith("scaled to tbsp") and "cup, chopped = 91 g" in line["basis"]
    n = _nutrients(response.json())
    assert n["energy_kcal"]["total"] == 14.0 and n["energy_kcal"]["estimated"] is True  # 11.375 x 1.23 = 13.99
