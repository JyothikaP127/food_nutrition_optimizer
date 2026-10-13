from decimal import Decimal

import pytest

from app.importers.fdc import DATASETS, ChecksumMismatchError, match_portion_unit, parse_archive, sha256_of, verify_archive
from app.nutrition_rules import select_energy_kcal, select_total_sugars
from app.recipes.parsing import parse_ingredient_line, split_ingredient_list
from tests.fdc_fixture import build_fdc_zip


@pytest.mark.parametrize(
    ("text", "quantity", "quantity_max", "unit", "name", "preparation", "status"),
    [
        ("1/2 teaspoon Turmeric powder", "0.5", None, "tsp", "Turmeric powder", None, "parsed"),
        ("2 sprig Curry leaves", "2", None, "sprig", "Curry leaves", None, "parsed"),
        ("250 grams Paneer - cubed", "250", None, "g", "Paneer", "cubed", "parsed"),
        ("1-1/2 cups Rice", "1.5", None, "cup", "Rice", None, "parsed"),
        ("2 to 3 Green Chillies - slit", "2", "3", None, "Green Chillies", "slit", "parsed"),
        ("2 - 3 Saffron strands", "2", "3", None, "Saffron strands", None, "parsed"),
        ("½ cup Curd", "0.5", None, "cup", "Curd", None, "parsed"),
        ("Salt - to taste", None, None, "to_taste", "Salt", "to taste", "parsed"),
        ("2-1 / 2 cups rice - cooked", None, None, "cup", "rice", "cooked", "partial"),  # garbled: not guessed
        ("Oil - as per use", None, None, None, "Oil", "as per use", "partial"),
        ("2 Cloves (Laung)", "2", None, None, "Cloves (Laung)", None, "parsed"),  # the spice, not a unit
        ("4 cloves Garlic", "4", None, "clove", "Garlic", None, "parsed"),
        ("Salt to taste", None, None, "to_taste", "Salt", "to taste", "parsed"),  # no dash
        ("1/0 cup Rice", None, None, "cup", "Rice", None, "partial"),  # zero denominator: no crash, no guess
        ("1 / 2 Cup Rice", "0.5", None, "cup", "Rice", None, "parsed"),  # spaced fraction (was read as 1)
        ("1 1 / 2 cups Milk", "1.5", None, "cup", "Milk", None, "parsed"),
        ("3 / 4 teaspoon Salt", "0.75", None, "tsp", "Salt", None, "parsed"),
        ("1 / 2 - 1 teaspoon Sugar", "0.5", "1", "tsp", "Sugar", None, "parsed"),  # a range of spaced fractions
    ],
)
def test_ingredient_line_parsing(text, quantity, quantity_max, unit, name, preparation, status) -> None:  # type: ignore[no-untyped-def]
    p = parse_ingredient_line(text)
    assert p.original_text == text
    assert p.quantity == (Decimal(quantity) if quantity else None)
    assert p.quantity_max == (Decimal(quantity_max) if quantity_max else None)
    assert (p.unit_code, p.name, p.preparation, p.parse_status) == (unit, name, preparation, status)


def test_non_latin_lines_are_kept_unparsed() -> None:
    p = parse_ingredient_line("1 कप नारियल - कस ले")
    assert p.parse_status == "unparsed" and p.name is None and p.original_text == "1 कप नारियल - कस ले"


def test_optional_marker() -> None:
    p = parse_ingredient_line("Coriander leaves - optional")
    assert p.is_optional and p.preparation is None


@pytest.mark.parametrize(
    ("text", "name", "preparation"),
    [
        ("10 Cashew nuts (Optional) - chopped", "Cashew nuts", "chopped"),
        ("Raisins - (optional)", "Raisins", None),
        ("Saffron strands - a pinch (optional), soaked", "Saffron strands", "a pinch, soaked"),
    ],
)
def test_parenthetical_optional_marker(text, name, preparation) -> None:  # type: ignore[no-untyped-def]
    p = parse_ingredient_line(text)
    assert p.is_optional and (p.name, p.preparation) == (name, preparation)


def test_optional_word_inside_a_name_is_not_a_marker() -> None:
    assert not parse_ingredient_line("1 cup Optional Mix").is_optional  # only "optional" on its own counts


def test_grams_only_for_exact_mass_units() -> None:
    assert parse_ingredient_line("250 grams Paneer").grams == Decimal("250")
    assert parse_ingredient_line("1 kg Chicken").grams == Decimal("1000")
    # Volume, count, unknown units and ranges are never converted here.
    for text in ("1 cup Rice", "2 Onions", "1 inch Ginger", "a pinch Hing", "100-150 grams Paneer"):
        assert parse_ingredient_line(text).grams is None, text


def test_split_ingredient_list_ignores_commas_in_parentheses() -> None:
    assert split_ingredient_list("1 cup Rice, 2 Tomatoes (ripe, red), Salt - to taste") == [
        "1 cup Rice", "2 Tomatoes (ripe, red)", "Salt - to taste",
    ]


def test_energy_selection_rule_is_explicit() -> None:
    assert select_energy_kcal({"energy_kcal": Decimal("31"), "energy_atwater_general_kcal": Decimal("39")}) == (
        Decimal("31"), "energy_kcal",
    )
    assert select_energy_kcal({"energy_atwater_general_kcal": Decimal("39"), "energy_atwater_specific_kcal": Decimal("32")}) == (
        Decimal("32"), "energy_atwater_specific_kcal",
    )
    assert select_energy_kcal({"protein_g": Decimal("3")}) is None  # missing energy is never estimated


def test_sugars_rule_depends_on_source() -> None:
    values = {"sugars_fdc_1063_g": Decimal("1"), "sugars_fdc_2000_g": Decimal("2")}
    assert select_total_sugars("usda_fdc_foundation", values) == (Decimal("1"), "sugars_fdc_1063_g")
    assert select_total_sugars("usda_fdc_sr_legacy", values) == (Decimal("2"), "sugars_fdc_2000_g")
    assert select_total_sugars("unknown_source", values) is None


@pytest.mark.parametrize(
    ("unit_name", "modifier", "expected"),
    [
        ("cup", None, ("cup", "source_measure_unit")),
        ("tablespoon", "chopped", ("tbsp", "source_measure_unit")),
        ("undetermined", "cup, chopped", ("cup", "modifier_prefix")),
        ("undetermined", "fl oz", ("fl_oz", "modifier_prefix")),
        ("undetermined", "oz, boneless", ("oz", "modifier_prefix")),
        ("undetermined", "tablespoon", ("tbsp", "modifier_prefix")),  # SR spells some portions out
        ("undetermined", "teaspoons, ground", ("tsp", "modifier_prefix")),
        ("undetermined", "tablespoons-worth", None),
        ("undetermined", "serving", None),
        ("undetermined", "cup-sized piece", None),
        ("medium", None, None),
    ],
)
def test_portion_unit_matching(unit_name, modifier, expected) -> None:  # type: ignore[no-untyped-def]
    assert match_portion_unit(unit_name, modifier) == expected


def test_checksum_verification(tmp_path) -> None:  # type: ignore[no-untyped-def]
    path = build_fdc_zip(tmp_path / "fixture.zip")
    actual = sha256_of(path)
    assert verify_archive(path, actual) == (actual, True)
    assert verify_archive(path, actual.upper()) == (actual, True)
    with pytest.raises(ChecksumMismatchError):
        verify_archive(path, "f" * 64)
    assert verify_archive(path, "f" * 64, allow_unverified=True) == (actual, False)


def test_approved_usda_archives_have_pinned_checksums() -> None:
    assert {k: d.sha256 for k, d in DATASETS.items()} == {
        "foundation": "70457ee9d9342f43bda2010318c85f04210c689fdeb9cd2da4c513b0e8dbc655",
        "sr_legacy": "b80817294b8850530aaedf2e515c02593b1824f763a0ff356e5c2081643e6fd0",
    }


def test_fdc_archive_parsing(tmp_path) -> None:  # type: ignore[no-untyped-def]
    archive = parse_archive(build_fdc_zip(tmp_path / "fixture.zip"), "sr_legacy_food")
    assert set(archive.foods) == {"900001", "900002"}  # lab sample skipped
    a, b = archive.foods["900001"], archive.foods["900002"]
    assert a.nutrients[1008][0] == Decimal("123.0")
    assert a.nutrients[1005][0] == Decimal("-0.25")  # kept as published
    assert 1062 not in a.nutrients  # kJ is not imported
    assert 1003 not in b.nutrients and archive.skipped_blank_amounts == 1  # blank amount -> no value
    assert [p["source_portion_id"] for p in b.portions] == ["13"]  # zero-gram portion skipped
    assert a.food_category == "Fixture category"
