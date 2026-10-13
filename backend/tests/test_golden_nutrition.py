"""Golden nutrition tests: hand-checked recipe calculations on REAL USDA FoodData Central records.

The foods below are transcribed from USDA FDC SR Legacy (April 2018 release, as imported in Phase 2): FDC id, exact
description, per-100 g core nutrient amounts (FDC nutrient ids 1008 energy kcal, 1003 protein, 1004 fat, 1005
carbohydrate by difference, 1079 fiber) and every published portion. They are written into an FDC-shaped archive and
loaded through the real importer, so portion-unit matching is exercised too. `GOLDEN_FOODS` can be compared with
the local USDA import (see docs/NUTRITION_METHOD.md, "Golden tests").

Every expected value was worked out by hand from those records (formula next to each value) and is NOT produced by
the calculator under test. US volume definitions used: 1 cup = 236.5882365 ml = 48 tsp = 16 tbsp = 8 fl oz.
1 oz = 28.349523125 g (exact).

The test catalogue below maps names to these foods only to exercise the calculation rules; it says nothing about
which real catalogue mappings are approved. The recipes are TEST FIXTURES ("Golden ..." titles).
"""

from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from app.importers.fdc import DatasetSpec, import_dataset, sha256_of
from app.importers.ingredients import load_catalog
from app.ingredient_catalog import SR, CatalogEntry, FdcRef
from app.models import DataSource, Recipe, RecipeIngredient
from app.nutrition.calculator import calculate_recipe_nutrition
from app.recipes.linking import link_recipe_ingredients
from app.recipes.parsing import parse_ingredient_line
from app.reference_data import units_by_code
from tests.fdc_fixture import build_fdc_zip

# fdc_id: (description, {fdc nutrient id: amount per 100 g}, [(seq, amount, modifier, gram weight)])
GOLDEN_FOODS: dict[str, tuple[str, dict[str, str], list[tuple[str, str, str, str]]]] = {
    "169761": ("Wheat flour, white, all-purpose, unenriched",
               {"1008": "364", "1003": "10.33", "1004": "0.98", "1005": "76.31", "1079": "2.7"}, [("1", "1", "cup", "125")]),
    "169655": ("Sugars, granulated",
               {"1008": "387", "1003": "0", "1004": "0", "1005": "99.98", "1079": "0"},
               [("1", "1", "serving packet", "2.8"), ("2", "1", "tsp", "4.2"), ("3", "1", "cup", "200"),
                ("4", "1", "serving 1 cube", "2.3")]),
    "170000": ("Onions, raw",
               {"1008": "40", "1003": "1.1", "1004": "0.1", "1005": "9.34", "1079": "1.7"},
               [("1", "1", "cup, chopped", "160"), ("2", "1", "cup, sliced", "115"), ("3", "1", "tbsp chopped", "10"),
                ("4", "1", "large", "150"), ("5", "1", 'slice, large (1/4" thick)', "38"), ("6", "1", 'medium (2-1/2" dia)', "110"),
                ("7", "1", 'slice, medium (1/8" thick)', "14"), ("8", "1", "small", "70"), ("9", "1", "slice, thin", "9"),
                ("10", "10", "rings", "60")]),
    "169230": ("Garlic, raw",
               {"1008": "149", "1003": "6.36", "1004": "0.5", "1005": "33.06", "1079": "2.1"},
               [("1", "1", "cup", "136"), ("2", "1", "tsp", "2.8"), ("3", "1", "clove", "3"), ("4", "3", "cloves", "9")]),
    "173468": ("Salt, table", {"1008": "0", "1003": "0", "1004": "0", "1005": "0", "1079": "0"},
               [("1", "1", "tsp", "6"), ("2", "1", "tbsp", "18"), ("3", "1", "cup", "292"), ("4", "1", "dash", "0.4")]),
    "173647": ("Beverages, water, tap, drinking", {"1008": "0", "1003": "0", "1004": "0", "1005": "0", "1079": "0"},
               [("1", "1", "fl oz", "29.6"), ("2", "1", "serving 8 fl oz", "237"), ("3", "1", "liter", "1000")]),
    "170931": ("Spices, pepper, black",
               {"1008": "251", "1003": "10.39", "1004": "3.26", "1005": "63.95", "1079": "25.3"},
               [("1", "1", "tsp, ground", "2.3"), ("2", "1", "tbsp, ground", "6.9"), ("3", "1", "tsp, whole", "2.9"),
                ("4", "1", "dash", "0.1")]),
    "167747": ("Lemon juice, raw",
               {"1008": "22", "1003": "0.35", "1004": "0.24", "1005": "6.9", "1079": "0.3"},
               [("1", "1", "cup", "244"), ("2", "1", "fl oz", "30.5"), ("3", "1", "lemon yields", "48"),
                ("4", "1", "wedge yields", "5.9")]),
    "171413": ("Oil, olive, salad or cooking", {"1008": "884", "1003": "0", "1004": "100", "1005": "0", "1079": "0"},
               [("1", "1", "tablespoon", "13.5"), ("2", "1", "cup", "216"), ("3", "1", "tsp", "4.5")]),
    "169997": ("Coriander (cilantro) leaves, raw",
               {"1008": "23", "1003": "2.13", "1004": "0.52", "1005": "3.67", "1079": "2.8"},
               [("1", "0.25", "cup", "4"), ("2", "9", "sprigs", "20")]),
    "171287": ("Egg, whole, raw, fresh",
               {"1008": "143", "1003": "12.56", "1004": "9.51", "1005": "0.72", "1079": "0"},
               [("1", "1", "large", "50"), ("2", "1", "extra large", "56"), ("3", "1", "jumbo", "63"),
                ("5", "1", "cup (4.86 large eggs)", "243"), ("6", "1", "medium", "44"), ("7", "1", "small", "38")]),
    "172241": ("Vinegar, balsamic",  # USDA publishes no fiber value for this food
               {"1008": "88", "1003": "0.49", "1004": "0", "1005": "17.03"},
               [("1", "1", "tbsp", "16"), ("2", "1", "cup", "255"), ("3", "1", "tsp", "5.3")]),
}

_NAMES = {"169761": ("maida", ("all-purpose flour",)), "169655": ("sugar", ()), "170000": ("onion", ("onions",)),
          "169230": ("garlic", ()), "173468": ("salt", ()), "173647": ("water", ()), "170931": ("black pepper", ()),
          "167747": ("lemon juice", ()), "171413": ("olive oil", ()), "169997": ("coriander leaves", ()),
          "171287": ("egg", ("eggs",)), "172241": ("balsamic vinegar", ())}
TEST_CATALOG = (
    *(CatalogEntry(name, aliases, FdcRef(SR, fid, GOLDEN_FOODS[fid][0]), "golden test") for fid, (name, aliases) in _NAMES.items()),
    CatalogEntry("asafoetida", (), None, "golden test: unresolved"),
)
KEYS = ("energy_kcal", "protein_g", "fat_g", "carbohydrate_g", "fiber_g")


def _archive_rows() -> tuple[list, list, list]:  # type: ignore[type-arg]
    foods, nutrients, portions = [], [], []
    for fid, (desc, values, por) in GOLDEN_FOODS.items():
        foods.append((fid, "sr_legacy_food", desc, "1", "2018-04-01"))
        nutrients += [(f"{fid}{nid}", fid, nid, amount, "") for nid, amount in values.items()]
        portions += [(f"{fid}{seq}", fid, seq, amount, "9999", "", modifier, grams) for seq, amount, modifier, grams in por]
    return foods, nutrients, portions


RECIPES: dict[str, tuple[int | None, list[str]]] = {
    "mass": (4, ["200 g Maida", "50 g Sugar"]),
    "mass_units": (2, ["1 kg Onion", "8 oz Sugar"]),
    "household": (1, ["2 tablespoons Olive oil", "1 cup Maida"]),
    "scaled_volume": (2, ["2 tsp Lemon juice", "1 tbsp Garlic - minced"]),
    "counts_published": (2, ["3 cloves Garlic", "2 sprigs Coriander leaves"]),
    "counts_unpublished": (2, ["2 Onions - finely chopped", "2 Eggs"]),
    "missing": (2, ["100 g Balsamic vinegar", "1 tsp Asafoetida", "50 g Mystery powder"]),
    "missing_is_not_zero": (1, ["100 g Balsamic vinegar", "100 g Sugar"]),
    "fractions": (4, ["1 1/2 cups Maida", "1 / 2 cup Maida", "½ cup Maida", "1-1/2 tsp Sugar"]),
    "ambiguous": (2, ["1-2 tbsp Olive oil", "2-1 / 2 cups Maida", "1 tsp Black pepper"]),
    "staples_and_optional": (4, ["200 g Maida", "1 cup Water", "Salt to taste", "Cashews - optional"]),
    "staples_baseline": (4, ["200 g Maida"]),
    "to_taste_nonzero": (4, ["200 g Maida", "Black pepper - to taste"]),
    "no_servings": (None, ["200 g Maida"]),
}


@pytest.fixture
def golden(db_session: Session, tmp_path) -> dict[str, Recipe]:  # type: ignore[no-untyped-def]
    foods, nutrients, portions = _archive_rows()
    path = build_fdc_zip(tmp_path / "golden.zip", foods=foods, nutrients=nutrients, portions=portions)
    import_dataset(db_session, DatasetSpec("sr_legacy", SR, "sr_legacy_food", "golden", "golden.zip", sha256_of(path)), path)
    load_catalog(db_session, TEST_CATALOG)
    source = DataSource(code="golden_fixture", name="Golden fixture", kind="recipes", license_name="fixture",
                        attribution_text="fixture", publication_status="approved", permission_status="verified")
    db_session.add(source)
    units = units_by_code(db_session)
    recipes = {}
    for key, (servings, lines) in RECIPES.items():
        r = Recipe(data_source=source, source_recipe_id=key, slug=f"golden-{key}", title=f"Golden {key}",
                   servings=servings, publication_status="approved")
        for pos, text in enumerate(lines, start=1):
            p = parse_ingredient_line(text)
            r.ingredients.append(RecipeIngredient(
                position=pos, original_text=p.original_text, quantity=p.quantity, quantity_max=p.quantity_max,
                unit_text=p.unit_text, unit=units.get(p.unit_code) if p.unit_code else None, ingredient_text=p.name,
                preparation=p.preparation, is_optional=p.is_optional, parse_status=p.parse_status,
                grams=p.grams, grams_method="mass_unit" if p.grams is not None else None,
            ))
        db_session.add(r)
        recipes[key] = r
    db_session.flush()
    link_recipe_ingredients(db_session)
    db_session.flush()
    for r in recipes.values():
        db_session.refresh(r)
    return recipes


def _calc(session: Session, recipe: Recipe, servings: int | None = None):  # type: ignore[no-untyped-def]
    result = calculate_recipe_nutrition(session, recipe, servings)
    return result, {n.key: n for n in result.nutrients}


def _close(actual: Decimal | None, expected: str | None) -> bool:
    if expected is None or actual is None:
        return actual is expected
    return abs(actual - Decimal(expected)) < Decimal("0.000001")


def _assert_totals(nutrients, expected: dict[str, str | None]) -> None:  # type: ignore[no-untyped-def]
    for key, value in expected.items():
        assert _close(nutrients[key].total, value), (key, nutrients[key].total, value)


def test_exact_mass_based_calculation(db_session: Session, golden) -> None:  # type: ignore[no-untyped-def]
    result, n = _calc(db_session, golden["mass"])
    # maida 200 g x (364, 10.33, 0.98, 76.31, 2.7)/100 + sugar 50 g x (387, 0, 0, 99.98, 0)/100
    _assert_totals(n, {"energy_kcal": "921.5",       # 728 + 193.5
                       "protein_g": "20.66",          # 20.66 + 0
                       "fat_g": "1.96",               # 1.96 + 0
                       "carbohydrate_g": "202.61",    # 152.62 + 49.99
                       "fiber_g": "5.4"})             # 5.4 + 0
    assert _close(n["energy_kcal"].per_serving, "230.375")  # 921.5 / 4 servings
    assert all(x.status == "complete" and not x.estimated for x in n.values())
    assert [ln.grams_method for ln in result.lines] == ["mass_unit", "mass_unit"]


def test_other_mass_units_use_exact_factors(db_session: Session, golden) -> None:  # type: ignore[no-untyped-def]
    _, n = _calc(db_session, golden["mass_units"])
    # onion 1000 g; sugar 8 oz = 8 x 28.349523125 = 226.796185 g, stored on the line to 0.1 mg (NUMERIC(12,4)): 226.7962 g
    _assert_totals(n, {"energy_kcal": "1277.701294",     # 400 + 226.7962 x 3.87
                       "carbohydrate_g": "320.15084076",   # 93.4 + 226.7962 x 0.9998
                       "protein_g": "11", "fat_g": "1", "fiber_g": "17"})
    assert not n["energy_kcal"].estimated


def test_household_measures_with_published_portions(db_session: Session, golden) -> None:  # type: ignore[no-untyped-def]
    result, n = _calc(db_session, golden["household"])
    # olive oil: USDA "1 tablespoon = 13.5 g" -> 27 g; maida: USDA "1 cup = 125 g" -> 125 g
    _assert_totals(n, {"energy_kcal": "693.68",      # 27 x 8.84 + 125 x 3.64 = 238.68 + 455
                       "protein_g": "12.9125",        # 0 + 125 x 0.1033
                       "fat_g": "28.225",             # 27 + 1.225
                       "carbohydrate_g": "95.3875",   # 0 + 125 x 0.7631
                       "fiber_g": "3.375"})           # 0 + 125 x 0.027
    assert all(x.status == "complete" and x.estimated for x in n.values() if x.key != "fiber_g")
    assert [ln.grams for ln in result.lines] == [Decimal("27"), Decimal("125")]
    assert result.lines[0].basis == "USDA portion: 1 tablespoon = 13.5 g"


def test_volume_scaled_only_when_published_portions_agree(db_session: Session, golden) -> None:  # type: ignore[no-untyped-def]
    result, n = _calc(db_session, golden["scaled_volume"])
    lemon, garlic = result.lines
    # Lemon juice has no tsp portion; "1 cup = 244 g" and "1 fl oz = 30.5 g" imply the same density
    # (244/236.5882365 = 30.5/29.5735295625), so 2 tsp = 2/48 cup = 2 x 244/48 = 61/6 g = 10.1666... g
    assert lemon.grams_method == "fdc_portion_scaled" and _close(lemon.grams, "10.166666667")
    assert _close(lemon.contributions["energy_kcal"], "2.236666667")  # 61/6 x 0.22
    # Garlic has no tbsp portion and its cup (136 g) and tsp (2.8 g) portions imply densities 1.19% apart: not converted
    assert garlic.reason == "ambiguous_portion" and garlic.grams is None
    assert n["energy_kcal"].status == "partial" and (n["energy_kcal"].known_lines, n["energy_kcal"].considered_lines) == (1, 2)


def test_count_units_only_with_a_published_weight(db_session: Session, golden) -> None:  # type: ignore[no-untyped-def]
    result, n = _calc(db_session, golden["counts_published"])
    # garlic: USDA "1 clove = 3 g" (and "3 cloves = 9 g") -> 9 g; coriander: USDA "9 sprigs = 20 g" -> 2 x 20/9 g
    assert [ln.grams_method for ln in result.lines] == ["fdc_portion", "fdc_portion"]
    assert _close(result.lines[0].grams, "9") and _close(result.lines[1].grams, "4.444444444")
    _assert_totals(n, {"energy_kcal": "14.432222222",  # 9 x 1.49 + 40/9 x 0.23 = 13.41 + 1.022222
                       "protein_g": "0.667066667",      # 0.5724 + 0.094667
                       "fat_g": "0.068111111",          # 0.045 + 0.023111
                       "carbohydrate_g": "3.138511111",  # 2.9754 + 0.163111
                       "fiber_g": "0.313444444"})       # 0.189 + 0.124444


def test_counts_without_a_stated_size_are_not_guessed(db_session: Session, golden) -> None:  # type: ignore[no-untyped-def]
    result, n = _calc(db_session, golden["counts_unpublished"])
    # USDA lists small/medium/large onions and eggs; "2 Onions" and "2 Eggs" don't say which: no weight is invented
    assert [ln.reason for ln in result.lines] == ["unit_not_convertible", "unit_not_convertible"]
    assert n["energy_kcal"].status == "unavailable" and n["energy_kcal"].total is None
    # egg fiber is published as exactly 0, so that line's fiber is known (0) whatever the amount; onion's isn't
    assert n["fiber_g"].status == "partial" and _close(n["fiber_g"].total, "0")


def test_missing_mappings_and_nutrients_stay_missing(db_session: Session, golden) -> None:  # type: ignore[no-untyped-def]
    result, n = _calc(db_session, golden["missing"])
    assert [ln.reason for ln in result.lines] == ["ok", "no_verified_food", "unrecognized_ingredient"]
    # Only the vinegar is known: 100 g x (88, 0.49, 0, 17.03) / 100; its fiber is not published
    _assert_totals(n, {"energy_kcal": "88", "protein_g": "0.49", "fat_g": "0", "carbohydrate_g": "17.03", "fiber_g": None})
    assert n["energy_kcal"].status == "partial" and n["fiber_g"].status == "unavailable"
    assert result.lines[2].contributions["energy_kcal"] is None  # 50 g of an unrecognised ingredient is never counted


def test_a_missing_nutrient_is_never_counted_as_zero(db_session: Session, golden) -> None:  # type: ignore[no-untyped-def]
    _, n = _calc(db_session, golden["missing_is_not_zero"])
    # sugar fiber = 0 (published), vinegar fiber = not published -> total 0 from the known line, but only partial
    assert n["fiber_g"].status == "partial" and _close(n["fiber_g"].total, "0")
    assert n["energy_kcal"].status == "complete" and _close(n["energy_kcal"].total, "475")  # 88 + 387


@pytest.mark.parametrize(("servings", "total", "per_serving"), [(6, "1382.25", "230.375"), (2, "460.75", "230.375")])
def test_serving_scaling(db_session: Session, golden, servings, total, per_serving) -> None:  # type: ignore[no-untyped-def]
    _, n = _calc(db_session, golden["mass"], servings)
    # recipe makes 4 servings with 921.5 kcal: x servings/4; per serving is unchanged
    assert _close(n["energy_kcal"].total, total) and _close(n["energy_kcal"].per_serving, per_serving)
    assert _close(n["carbohydrate_g"].total, str(Decimal("202.61") * servings / 4))


def test_recipe_without_serving_count_has_no_per_serving_value(db_session: Session, golden) -> None:  # type: ignore[no-untyped-def]
    result, n = _calc(db_session, golden["no_servings"], 6)
    assert _close(n["energy_kcal"].total, "728") and n["energy_kcal"].per_serving is None  # not scaled: base unknown
    assert result.requested_servings is None


def test_fractions_mixed_numbers_and_spaced_fractions(db_session: Session, golden) -> None:  # type: ignore[no-untyped-def]
    result, n = _calc(db_session, golden["fractions"])
    # maida (1.5 + 0.5 + 0.5) cups x 125 g = 312.5 g; sugar 1.5 tsp x 4.2 g = 6.3 g
    assert [ln.grams for ln in result.lines] == [Decimal("187.5"), Decimal("62.5"), Decimal("62.5"), Decimal("6.3")]
    _assert_totals(n, {"energy_kcal": "1161.881",       # 312.5 x 3.64 + 6.3 x 3.87 = 1137.5 + 24.381
                       "protein_g": "32.28125",          # 312.5 x 0.1033
                       "fat_g": "3.0625",                # 312.5 x 0.0098
                       "carbohydrate_g": "244.76749",    # 238.46875 + 6.29874
                       "fiber_g": "8.4375"})             # 312.5 x 0.027


def test_ranges_and_ambiguous_quantities_are_not_guessed(db_session: Session, golden) -> None:  # type: ignore[no-untyped-def]
    result, n = _calc(db_session, golden["ambiguous"])
    # "1-2 tbsp": a range; "2-1 / 2 cups": unreadable; black pepper "tsp, ground" 2.3 g vs "tsp, whole" 2.9 g disagree
    assert [ln.reason for ln in result.lines] == ["quantity_range", "no_quantity", "ambiguous_portion"]
    assert n["energy_kcal"].status == "unavailable"


def test_water_salt_and_optional_lines_do_not_change_totals(db_session: Session, golden) -> None:  # type: ignore[no-untyped-def]
    with_staples, n = _calc(db_session, golden["staples_and_optional"])
    _, base = _calc(db_session, golden["staples_baseline"])
    # water (1 cup = 8 x 29.6 g = 236.8 g) and salt ("to taste") are known zeros; the optional line is excluded
    assert [ln.reason for ln in with_staples.lines] == ["ok", "ok", "to_taste", "optional"]
    assert _close(with_staples.lines[1].grams, "236.8")
    for key in KEYS:
        assert n[key].total == base[key].total and n[key].status == base[key].status == "complete"
        assert not n[key].estimated  # zero contributions never make a value "estimated"
    _assert_totals(n, {"energy_kcal": "728", "protein_g": "20.66", "fat_g": "1.96", "carbohydrate_g": "152.62", "fiber_g": "5.4"})
    assert (n["energy_kcal"].known_lines, n["energy_kcal"].considered_lines) == (3, 3)


def test_to_taste_with_a_nonzero_food_is_unknown(db_session: Session, golden) -> None:  # type: ignore[no-untyped-def]
    result, n = _calc(db_session, golden["to_taste_nonzero"])
    assert result.lines[1].reason == "to_taste"
    assert n["energy_kcal"].status == "partial" and _close(n["energy_kcal"].total, "728")


def test_proposed_mappings_are_never_used_unless_evaluating(db_session: Session, golden) -> None:  # type: ignore[no-untyped-def]
    ref = GOLDEN_FOODS["171413"][0]
    load_catalog(db_session, (*TEST_CATALOG, CatalogEntry("pending oil", (), None, "awaiting review", proposed=FdcRef(SR, "171413", ref))))
    recipe = golden["mass"]
    recipe.ingredients.append(RecipeIngredient(position=3, original_text="10 g Pending oil", quantity=Decimal(10),
                                               ingredient_text="Pending oil", parse_status="parsed", grams=Decimal(10),
                                               grams_method="mass_unit"))
    db_session.flush()
    link_recipe_ingredients(db_session)
    db_session.refresh(recipe)
    default, n = _calc(db_session, recipe)
    assert default.lines[2].reason == "no_verified_food" and n["energy_kcal"].status == "partial"
    evaluated = calculate_recipe_nutrition(db_session, recipe, mapping_statuses=("verified", "proposed"))
    energy = {x.key: x for x in evaluated.nutrients}["energy_kcal"]
    assert energy.status == "complete" and _close(energy.total, "1009.9")  # 921.5 + 10 x 8.84
