"""Database tests. They run only against TEST_DATABASE_URL (see conftest.py) and roll back their changes."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from alembic import command
from app.config import Settings
from app.importers.fdc import ChecksumMismatchError, DatasetSpec, import_dataset, sha256_of
from app.models import (
    Base,
    DataSource,
    Food,
    FoodNutrient,
    FoodPortion,
    Ingredient,
    IngredientFoodMapping,
    Nutrient,
    Recipe,
    RecipeIngredient,
    RecipeInstruction,
    Unit,
)
from app.recipes.visibility import visible_recipes
from app.reference_data import UNITS, seed_reference_data
from tests.conftest import alembic_config, schema_engine
from tests.fdc_fixture import DEFAULT_NUTRIENTS, build_fdc_zip


def fixture_spec(path: Path) -> DatasetSpec:
    """Spec for a fixture archive, pinned to that archive's own checksum (as real datasets are)."""
    return DatasetSpec("sr_legacy", "usda_fdc_sr_legacy", "sr_legacy_food", "fixture-1", "fixture.zip", sha256_of(path))


def make_source(session: Session, code: str, status: str = "approved") -> DataSource:
    source = DataSource(code=code, name=code, kind="recipes", license_name="test", attribution_text="test fixture",
                        publication_status=status, permission_status="verified" if status == "approved" else "unreviewed")
    session.add(source)
    session.flush()
    return source


def make_recipe(session: Session, source: DataSource, sid: str, status: str = "approved") -> Recipe:
    recipe = Recipe(data_source=source, source_recipe_id=sid, slug=f"fixture-{sid}-{uuid.uuid4().hex[:6]}",
                    title=f"Fixture recipe {sid}", publication_status=status)
    session.add(recipe)
    session.flush()
    return recipe


# --- migrations -----------------------------------------------------------------------------------

def test_migration_upgrade_downgrade_roundtrip(test_database_url: str) -> None:
    schema = f"test_migration_{uuid.uuid4().hex[:10]}"
    admin = create_engine(test_database_url)
    with admin.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = schema_engine(test_database_url, schema)
    try:
        with engine.begin() as conn:
            command.upgrade(alembic_config(conn), "head")
        assert set(Base.metadata.tables) <= set(inspect(engine).get_table_names())
        with engine.connect() as conn:  # models and migrations agree exactly
            assert compare_metadata(MigrationContext.configure(conn), Base.metadata) == []
        with engine.begin() as conn:
            command.downgrade(alembic_config(conn), "base")
        assert inspect(engine).get_table_names() == ["alembic_version"]
        with engine.begin() as conn:
            command.upgrade(alembic_config(conn), "head")
    finally:
        engine.dispose()
        with admin.begin() as conn:
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))  # only the schema created above
        admin.dispose()


# --- constraints and relationships ----------------------------------------------------------------

def test_reference_seed_is_idempotent(db_session: Session) -> None:
    seed_reference_data(db_session)
    seed_reference_data(db_session)
    assert db_session.scalar(select(func.count()).select_from(Unit)) == 17
    assert db_session.scalar(select(func.count()).select_from(Nutrient)) == 10
    cup = db_session.scalars(select(Unit).where(Unit.code == "cup")).one()
    assert cup.kind == "volume" and cup.grams_per_unit is None  # volume never has a fixed gram factor


def test_mass_units_require_a_gram_factor(db_session: Session) -> None:
    db_session.add(Unit(code="bad", name="bad", kind="mass"))
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_recipe_ingredient_grams_need_a_documented_method(db_session: Session) -> None:
    recipe = make_recipe(db_session, make_source(db_session, "fixture_src"), "1")
    db_session.add(RecipeIngredient(recipe=recipe, position=1, original_text="100 g Rice", grams=Decimal("100")))
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_fdc_portion_method_requires_portion_reference(db_session: Session) -> None:
    recipe = make_recipe(db_session, make_source(db_session, "fixture_src"), "1")
    db_session.add(RecipeIngredient(recipe=recipe, position=1, original_text="1 cup Rice",
                                    grams=Decimal("185"), grams_method="fdc_portion"))
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_invalid_quantity_range_rejected(db_session: Session) -> None:
    recipe = make_recipe(db_session, make_source(db_session, "fixture_src"), "1")
    db_session.add(RecipeIngredient(recipe=recipe, position=1, original_text="3-2 Chillies",
                                    quantity=Decimal("3"), quantity_max=Decimal("2")))
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_recipe_children_are_ordered_and_cascade(db_session: Session) -> None:
    recipe = make_recipe(db_session, make_source(db_session, "fixture_src"), "1")
    recipe.instructions = [RecipeInstruction(step_number=2, text="Second"), RecipeInstruction(step_number=1, text="First")]
    recipe.ingredients = [RecipeIngredient(position=1, original_text="Salt - to taste", parse_status="parsed")]
    db_session.flush()
    db_session.expire_all()
    loaded = db_session.get(Recipe, recipe.id)
    assert [s.text for s in loaded.instructions] == ["First", "Second"]
    assert loaded.data_source.code == "fixture_src"
    db_session.delete(loaded)
    db_session.flush()
    assert db_session.scalar(select(func.count()).select_from(RecipeInstruction)) == 0


def test_duplicate_source_recipe_ids_rejected(db_session: Session) -> None:
    source = make_source(db_session, "fixture_src")
    make_recipe(db_session, source, "42")
    with pytest.raises(IntegrityError):
        make_recipe(db_session, source, "42")


def test_only_one_verified_food_mapping_per_ingredient(db_session: Session, tmp_path) -> None:  # type: ignore[no-untyped-def]
    path = build_fdc_zip(tmp_path / "fixture.zip")
    import_dataset(db_session, fixture_spec(path), path)
    food_a, food_b = db_session.scalars(select(Food).order_by(Food.source_food_id)).all()
    ingredient = Ingredient(name="fixture ingredient")
    now = datetime.now(UTC)
    ingredient.food_mappings = [
        IngredientFoodMapping(food=food_a, status="verified", rationale="fixture", verified_at=now),
        IngredientFoodMapping(food=food_b, status="verified", rationale="fixture", verified_at=now),
    ]
    db_session.add(ingredient)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_ingredient_names_must_be_normalised(db_session: Session) -> None:
    db_session.add(Ingredient(name="Toor Dal "))
    with pytest.raises(IntegrityError):
        db_session.flush()


# --- USDA import ------------------------------------------------------------------------------------

def _counts(session: Session) -> tuple[int, int, int]:
    return (
        session.scalar(select(func.count()).select_from(Food)),
        session.scalar(select(func.count()).select_from(FoodNutrient)),
        session.scalar(select(func.count()).select_from(FoodPortion)),
    )


def test_fdc_import_is_idempotent_and_traceable(db_session: Session, tmp_path) -> None:  # type: ignore[no-untyped-def]
    path = build_fdc_zip(tmp_path / "fixture.zip")
    first = import_dataset(db_session, fixture_spec(path), path)
    counts = _counts(db_session)
    second = import_dataset(db_session, fixture_spec(path), path)
    assert _counts(db_session) == counts == (2, 4, 3)
    assert first.sha256 == second.sha256 and len(first.sha256) == 64

    food = db_session.scalars(select(Food).where(Food.source_food_id == "900001")).one()
    assert food.release.version == "fixture-1" and food.release.sha256 == first.sha256
    assert food.data_source.code == "usda_fdc_sr_legacy" and food.data_source.license_name.startswith("CC0")
    values = {fn.nutrient.code: fn.amount_per_100g for fn in food.nutrients}
    assert values["energy_kcal"] == Decimal("123.0000")
    assert values["carbohydrate_by_difference_g"] == Decimal("-0.2500")
    missing = db_session.scalars(select(Food).where(Food.source_food_id == "900002")).one()
    assert "protein_g" not in {fn.nutrient.code for fn in missing.nutrients}  # blank stays missing
    portions = {p.source_portion_id: p for p in food.portions}
    assert portions["11"].unit.code == "cup" and portions["11"].unit_match_method == "modifier_prefix"
    assert portions["12"].unit is None  # "serving" is not a unit we can use


def test_fdc_reimport_updates_values_and_removes_stale_rows(db_session: Session, tmp_path) -> None:  # type: ignore[no-untyped-def]
    v1 = build_fdc_zip(tmp_path / "v1.zip")
    import_dataset(db_session, fixture_spec(v1), v1)
    changed = [(i, f, n, "130.0" if n == "1008" else a, d) for i, f, n, a, d in DEFAULT_NUTRIENTS if n != "1003"]
    v2 = build_fdc_zip(tmp_path / "v2.zip", nutrients=changed)
    report = import_dataset(db_session, fixture_spec(v2), v2)
    assert report.stale_nutrient_values_removed == 1
    db_session.expire_all()
    food = db_session.scalars(select(Food).where(Food.source_food_id == "900001")).one()
    values = {fn.nutrient.code: fn.amount_per_100g for fn in food.nutrients}
    assert values["energy_kcal"] == Decimal("130.0000") and "protein_g" not in values


def test_published_precision_is_kept_exactly(db_session: Session, tmp_path) -> None:  # type: ignore[no-untyped-def]
    path = build_fdc_zip(tmp_path / "fixture.zip")
    import_dataset(db_session, fixture_spec(path), path)
    food = db_session.scalars(select(Food).where(Food.source_food_id == "900002")).one()
    fat = {fn.nutrient.code: fn.amount_per_100g for fn in food.nutrients}["total_fat_g"]
    assert str(fat) == "7.12345678"  # 8 decimal places, not rounded


def test_unit_factors_match_their_exact_definitions(db_session: Session) -> None:
    seed_reference_data(db_session)
    db_session.expire_all()
    stored = {u.code: (u.grams_per_unit, u.milliliters_per_unit) for u in db_session.scalars(select(Unit))}
    for code, _name, _kind, grams, ml, _note in UNITS:
        assert stored[code] == (grams, ml), code  # e.g. tbsp == 14.78676478125 exactly


def test_checksum_mismatch_imports_nothing(db_session: Session, tmp_path) -> None:  # type: ignore[no-untyped-def]
    path = build_fdc_zip(tmp_path / "fixture.zip")
    wrong = DatasetSpec("sr_legacy", "usda_fdc_sr_legacy", "sr_legacy_food", "fixture-1", "fixture.zip", "0" * 64)
    with pytest.raises(ChecksumMismatchError):
        import_dataset(db_session, wrong, path)
    assert _counts(db_session) == (0, 0, 0)


def test_unverified_import_is_opt_in_and_labelled(db_session: Session, tmp_path) -> None:  # type: ignore[no-untyped-def]
    path = build_fdc_zip(tmp_path / "fixture.zip")
    wrong = DatasetSpec("sr_legacy", "usda_fdc_sr_legacy", "sr_legacy_food", "fixture-1", "fixture.zip", "0" * 64)
    report = import_dataset(db_session, wrong, path, allow_unverified_checksum=True)
    assert not report.checksum_verified
    food = db_session.scalars(select(Food).where(Food.source_food_id == "900001")).one()
    assert food.release.version == "fixture-1-unverified" and food.release.sha256 == sha256_of(path)


# --- recipe publication rules -----------------------------------------------------------------------

def test_unapproved_recipes_are_hidden_unless_explicitly_allowed(db_session: Session) -> None:
    approved = make_source(db_session, "fixture_approved", "approved")
    pending = make_source(db_session, "fixture_pending", "pending_review")
    make_recipe(db_session, approved, "a", "approved")
    make_recipe(db_session, approved, "b", "pending_review")
    make_recipe(db_session, pending, "c", "approved")
    make_recipe(db_session, pending, "d", "excluded")

    def visible(**kw: object) -> set[str]:
        kw.setdefault("environment", "test")
        return {r.source_recipe_id for r in db_session.scalars(visible_recipes(Settings(_env_file=None, **kw)))}  # type: ignore[call-arg]

    assert visible() == {"a"}
    assert visible(environment="development", allow_unapproved_recipe_sources=True) == {"a", "b", "c"}
