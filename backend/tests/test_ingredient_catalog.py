"""Ingredient catalogue: static checks (no database) and loader behaviour (test database only)."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.importers.fdc import DatasetSpec, import_dataset, sha256_of
from app.importers.ingredients import CatalogError, load_catalog, validate_catalog
from app.ingredient_catalog import CATALOG, SR, CatalogEntry, FdcRef
from app.models import Ingredient, IngredientAlias, IngredientFoodMapping
from tests.fdc_fixture import build_fdc_zip


def test_real_catalogue_is_consistent() -> None:
    validate_catalog()  # unique, normalised names and aliases, every entry has a rationale
    mapped = [e for e in CATALOG if e.fdc]
    assert mapped and all(e.fdc.fdc_id.isdigit() and e.fdc.description for e in mapped)  # type: ignore[union-attr]
    assert all(e.fdc.source_code in ("usda_fdc_sr_legacy", "usda_fdc_foundation") for e in mapped)  # type: ignore[union-attr]


def test_known_uncertain_ingredients_stay_unresolved() -> None:
    unresolved = {e.name for e in CATALOG if e.fdc is None}
    assert {"toor dal", "urad dal", "moong dal", "chana dal", "curry leaves", "jaggery", "paneer", "asafoetida",
            "bay leaf", "mustard seeds", "white rice", "milk", "curd"} <= unresolved


def test_us_chili_powder_blend_is_never_used() -> None:
    assert not any(e.fdc and e.fdc.description == "Spices, chili powder" for e in CATALOG)


@pytest.mark.parametrize(
    "entries",
    [
        (CatalogEntry("rice", ("chawal",), None, "x"), CatalogEntry("chawal", (), None, "x")),  # duplicate term
        (CatalogEntry("Rice ", (), None, "x"),),  # not normalised
        (CatalogEntry("rice", (), None, " "),),  # missing rationale
    ],
)
def test_invalid_catalogues_are_rejected(entries) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(CatalogError):
        validate_catalog(entries)


def _import_fixture(session: Session, tmp_path) -> None:  # type: ignore[no-untyped-def]
    path = build_fdc_zip(tmp_path / "fixture.zip")
    import_dataset(session, DatasetSpec("sr_legacy", SR, "sr_legacy_food", "fixture-1", "fixture.zip", sha256_of(path)), path)


FIXTURE_ENTRY = CatalogEntry("fixture ingredient", ("fixture alias",),
                             FdcRef(SR, "900001", "FIXTURE food with energy 1008"), "test fixture")


def _counts(session: Session) -> tuple[int, int, int]:
    return tuple(session.scalar(select(func.count()).select_from(m)) for m in (Ingredient, IngredientAlias, IngredientFoodMapping))  # type: ignore[return-value]


def test_loader_is_idempotent_and_traceable(db_session: Session, tmp_path) -> None:  # type: ignore[no-untyped-def]
    _import_fixture(db_session, tmp_path)
    unresolved = CatalogEntry("fixture unresolved", ("fixture unresolved alias",), None, "no source")
    first = load_catalog(db_session, (FIXTURE_ENTRY, unresolved))
    counts = _counts(db_session)
    load_catalog(db_session, (FIXTURE_ENTRY, unresolved))
    assert _counts(db_session) == counts == (2, 2, 1)
    assert (first.verified_mappings, first.unresolved) == (1, 1)
    mapping = db_session.scalars(select(IngredientFoodMapping)).one()
    assert mapping.status == "verified" and mapping.verified_at is not None
    assert mapping.verified_by.startswith("catalog ") and mapping.food.source_food_id == "900001"


def test_loader_rejects_a_description_mismatch(db_session: Session, tmp_path) -> None:  # type: ignore[no-untyped-def]
    _import_fixture(db_session, tmp_path)
    wrong = CatalogEntry("fixture ingredient", (), FdcRef(SR, "900001", "Some other food"), "test fixture")
    with pytest.raises(CatalogError):
        load_catalog(db_session, (wrong,))


def test_loader_rejects_unknown_fdc_ids(db_session: Session, tmp_path) -> None:  # type: ignore[no-untyped-def]
    _import_fixture(db_session, tmp_path)
    missing = CatalogEntry("fixture ingredient", (), FdcRef(SR, "999999", "Missing"), "test fixture")
    with pytest.raises(CatalogError):
        load_catalog(db_session, (missing,))


def test_mapping_removed_from_catalogue_is_demoted(db_session: Session, tmp_path) -> None:  # type: ignore[no-untyped-def]
    _import_fixture(db_session, tmp_path)
    load_catalog(db_session, (FIXTURE_ENTRY,))
    report = load_catalog(db_session, (CatalogEntry("fixture ingredient", ("fixture alias",), None, "now uncertain"),))
    assert report.demoted == 1
    mapping = db_session.scalars(select(IngredientFoodMapping)).one()
    assert mapping.status == "rejected" and mapping.verified_at is None
