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
    unresolved = {e.name for e in CATALOG if e.fdc is None and e.proposed is None}
    assert {"toor dal", "urad dal", "moong dal", "chana dal", "curry leaves", "jaggery", "paneer", "asafoetida",
            "bay leaf", "mustard seeds", "white rice", "milk", "curd",
            # v3: variant, fat content, hull state or meaning not stated
            "sesame seeds", "fresh cream", "soy sauce", "baking powder", "corn flour", "capsicum", "chicken breast"} <= unresolved


def test_proposals_are_not_verified_until_approved() -> None:
    # C3 proposals await the owner's review: none of the new v3 ingredients has a verified food yet
    for name in ("olive oil", "button mushrooms", "poppy seeds", "basil leaves", "sweet corn", "pistachios", "broccoli"):
        entry = next(e for e in CATALOG if e.name == name)
        assert entry.fdc is None and entry.proposed is not None


def _entry(name: str) -> CatalogEntry:
    return next(e for e in CATALOG if e.name == name)


def test_c3_review_decisions() -> None:
    # corn flour and cornstarch are separate; corn flour stays unresolved and is never an alias of cornstarch
    assert _entry("corn flour").fdc is None and _entry("corn flour").proposed is None
    assert "corn flour" not in _entry("cornstarch").aliases and "cornflour" not in _entry("cornstarch").aliases
    # kashmiri chilli powder is no longer cayenne; it is its own unresolved ingredient
    assert not any("kashmiri" in a for a in _entry("red chilli powder").aliases)
    assert _entry("kashmiri red chilli powder").fdc is None and "kashmiri chilli powder" in _entry("kashmiri red chilli powder").aliases
    # caster sugar is not an alias of granulated sugar (no published caster-sugar volume weights)
    assert "caster sugar" not in _entry("sugar").aliases and _entry("caster sugar").fdc is None
    assert "whole egg" in _entry("egg").aliases and _entry("egg").fdc.description == "Egg, whole, raw, fresh"  # type: ignore[union-attr]
    assert _entry("garlic").fdc == FdcRef(SR, "169230", "Garlic, raw") and _entry("garlic").proposed is None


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


PROPOSAL_ENTRY = CatalogEntry("fixture proposal", ("fixture proposal alias",), None, "awaiting review",
                              proposed=FdcRef(SR, "900001", "FIXTURE food with energy 1008"))


def test_proposed_mapping_is_loaded_as_proposed_and_withdrawn_when_dropped(db_session: Session, tmp_path) -> None:  # type: ignore[no-untyped-def]
    _import_fixture(db_session, tmp_path)
    report = load_catalog(db_session, (PROPOSAL_ENTRY,))
    load_catalog(db_session, (PROPOSAL_ENTRY,))  # idempotent
    mapping = db_session.scalars(select(IngredientFoodMapping)).one()
    assert (report.proposed_mappings, report.verified_mappings) == (1, 0)
    assert mapping.status == "proposed" and mapping.verified_at is None
    assert mapping.verified_by.startswith("proposed by catalog ")
    report = load_catalog(db_session, (CatalogEntry("fixture proposal", (), None, "proposal dropped"),))
    assert report.withdrawn == 1 and mapping.status == "rejected"


def test_approving_a_proposal_makes_it_verified(db_session: Session, tmp_path) -> None:  # type: ignore[no-untyped-def]
    _import_fixture(db_session, tmp_path)
    load_catalog(db_session, (PROPOSAL_ENTRY,))
    approved = CatalogEntry("fixture proposal", (), FdcRef(SR, "900001", "FIXTURE food with energy 1008"), "approved")
    report = load_catalog(db_session, (approved,))
    mapping = db_session.scalars(select(IngredientFoodMapping)).one()
    assert mapping.status == "verified" and mapping.verified_at is not None
    assert report.withdrawn == 0  # upgraded, not counted as withdrawn


def test_alias_can_move_between_entries_and_stale_links_are_refreshed(db_session: Session, tmp_path) -> None:  # type: ignore[no-untyped-def]
    from app.models import DataSource, Recipe, RecipeIngredient
    from app.recipes.linking import link_recipe_ingredients, refresh_stale_links

    _import_fixture(db_session, tmp_path)
    load_catalog(db_session, (CatalogEntry("hot powder", ("mild powder",), FdcRef(SR, "900001", "FIXTURE food with energy 1008"), "x"),))
    source = DataSource(code="fx", name="fx", kind="recipes", license_name="fx", attribution_text="fx", publication_status="approved",
                        permission_status="verified")
    recipe = Recipe(data_source=source, source_recipe_id="1", slug="fx-1", title="fx", publication_status="approved")
    recipe.ingredients.append(RecipeIngredient(position=1, original_text="1 tsp Mild powder", ingredient_text="Mild powder",
                                               parse_status="parsed"))
    db_session.add(recipe)
    db_session.flush()
    link_recipe_ingredients(db_session)
    hot = db_session.scalars(select(Ingredient).where(Ingredient.name == "hot powder")).one()
    assert recipe.ingredients[0].ingredient_id == hot.id
    # the alias moves to its own unresolved entry
    report = load_catalog(db_session, (CatalogEntry("hot powder", (), FdcRef(SR, "900001", "FIXTURE food with energy 1008"), "x"),
                                       CatalogEntry("mild powder entry", ("mild powder",), None, "no source")))
    assert report.aliases_removed == 1
    assert refresh_stale_links(db_session) == 1
    mild = db_session.scalars(select(Ingredient).where(Ingredient.name == "mild powder entry")).one()
    db_session.refresh(recipe.ingredients[0])
    assert recipe.ingredients[0].ingredient_id == mild.id
    assert refresh_stale_links(db_session) == 0  # idempotent


def test_proposal_identical_to_the_verified_food_is_rejected() -> None:
    ref = FdcRef(SR, "900001", "FIXTURE food with energy 1008")
    with pytest.raises(CatalogError):
        validate_catalog((CatalogEntry("x", (), ref, "x", proposed=ref),))


def test_mapping_removed_from_catalogue_is_demoted(db_session: Session, tmp_path) -> None:  # type: ignore[no-untyped-def]
    _import_fixture(db_session, tmp_path)
    load_catalog(db_session, (FIXTURE_ENTRY,))
    report = load_catalog(db_session, (CatalogEntry("fixture ingredient", ("fixture alias",), None, "now uncertain"),))
    assert report.demoted == 1
    mapping = db_session.scalars(select(IngredientFoodMapping)).one()
    assert mapping.status == "rejected" and mapping.verified_at is None
