"""Reference vocabularies seeded into the database: units, nutrients and nutrition data sources.

Everything here is a definition, not measured data:
  * Unit factors are exact legal definitions (US customary units, as used by USDA FDC portions).
  * Nutrients are identified by their FDC nutrient id. Different energy methods and the two FDC
    "sugars" ids are kept as separate nutrients and never merged (see app/nutrition_rules.py).
"""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import DataSource, Nutrient, Unit

# code, name, kind, grams_per_unit, milliliters_per_unit, note
UNITS: list[tuple[str, str, str, Decimal | None, Decimal | None, str]] = [
    ("g", "gram", "mass", Decimal("1"), None, "SI"),
    ("kg", "kilogram", "mass", Decimal("1000"), None, "SI"),
    ("mg", "milligram", "mass", Decimal("0.001"), None, "SI"),
    ("oz", "ounce (avoirdupois)", "mass", Decimal("28.349523125"), None, "International avoirdupois ounce, exact"),
    ("lb", "pound (avoirdupois)", "mass", Decimal("453.59237"), None, "International avoirdupois pound, exact"),
    ("ml", "millilitre", "volume", None, Decimal("1"), "SI"),
    ("l", "litre", "volume", None, Decimal("1000"), "SI"),
    ("tsp", "teaspoon (US)", "volume", None, Decimal("4.92892159375"), "US customary teaspoon, exact"),
    ("tbsp", "tablespoon (US)", "volume", None, Decimal("14.78676478125"), "US customary tablespoon, exact"),
    ("cup", "cup (US customary)", "volume", None, Decimal("236.5882365"), "US customary cup, exact. Metric cup is 250 ml"),
    ("fl_oz", "fluid ounce (US)", "volume", None, Decimal("29.5735295625"), "US customary fluid ounce, exact"),
    ("piece", "piece / whole item", "count", None, None, "Size varies; needs a food-specific weight"),
    ("clove", "clove", "count", None, None, "e.g. garlic; needs a food-specific weight"),
    ("sprig", "sprig", "count", None, None, "e.g. curry leaves; needs a food-specific weight"),
    ("pinch", "pinch", "other", None, None, "Not a defined quantity"),
    ("inch", "inch (piece length)", "other", None, None, "e.g. '1 inch ginger'; not a weight"),
    ("to_taste", "to taste", "other", None, None, "No quantity given"),
]

# FDC nutrient id, code, name, unit, description
NUTRIENTS: list[tuple[int, str, str, str, str]] = [
    (1008, "energy_kcal", "Energy", "kcal", "FDC 'Energy' (nutrient 208). Reported for all SR Legacy foods."),
    (2047, "energy_atwater_general_kcal", "Energy (Atwater General Factors)", "kcal", "FDC nutrient 957. Foundation Foods."),
    (2048, "energy_atwater_specific_kcal", "Energy (Atwater Specific Factors)", "kcal", "FDC nutrient 958. Foundation Foods."),
    (1003, "protein_g", "Protein", "g", "FDC nutrient 203."),
    (1004, "total_fat_g", "Total lipid (fat)", "g", "FDC nutrient 204."),
    (1005, "carbohydrate_by_difference_g", "Carbohydrate, by difference", "g", "FDC nutrient 205."),
    (1079, "fiber_total_dietary_g", "Fiber, total dietary", "g", "FDC nutrient 291."),
    (1093, "sodium_mg", "Sodium, Na", "mg", "FDC nutrient 307."),
    (1063, "sugars_fdc_1063_g", "Sugars (FDC id 1063)", "g",
     "Named 'Sugars, Total' in Foundation Foods but 'Sugars, Total NLEA' in SR Legacy."),
    (2000, "sugars_fdc_2000_g", "Sugars (FDC id 2000)", "g",
     "Named 'Sugars, Total' in SR Legacy but 'Total Sugars' in Foundation Foods."),
]

FDC_CITATION = "U.S. Department of Agriculture, Agricultural Research Service. FoodData Central, 2019. fdc.nal.usda.gov."
FDC_LICENSE = ("CC0 1.0 Universal (public domain)", "https://creativecommons.org/publicdomain/zero/1.0/")

# code -> (name, FDC data_type that is imported)
NUTRITION_SOURCES = {
    "usda_fdc_foundation": ("USDA FoodData Central: Foundation Foods", "foundation_food"),
    "usda_fdc_sr_legacy": ("USDA FoodData Central: SR Legacy", "sr_legacy_food"),
}


def _upsert(session: Session, model: type, key: str, values: dict[str, object]) -> None:
    """INSERT ... ON CONFLICT (key) DO UPDATE every supplied column except the key."""
    stmt = insert(model).values(**values)
    session.execute(
        stmt.on_conflict_do_update(
            index_elements=[key], set_={k: stmt.excluded[k] for k in values if k != key}
        )
    )


def seed_reference_data(session: Session) -> None:
    """Insert or update units, nutrients and the USDA source records. Safe to run repeatedly."""
    for code, name, kind, grams, ml, note in UNITS:
        _upsert(session, Unit, "code", dict(
            code=code, name=name, kind=kind, grams_per_unit=grams, milliliters_per_unit=ml, definition_note=note
        ))

    for fdc_id, code, name, unit, description in NUTRIENTS:
        _upsert(session, Nutrient, "code", dict(
            fdc_nutrient_id=fdc_id, code=code, name=name, unit=unit, description=description
        ))

    for code, (name, _) in NUTRITION_SOURCES.items():
        _upsert(session, DataSource, "code", dict(
            code=code,
            name=name,
            kind="nutrition",
            publisher="U.S. Department of Agriculture, Agricultural Research Service",
            homepage_url="https://fdc.nal.usda.gov/",
            license_name=FDC_LICENSE[0],
            license_url=FDC_LICENSE[1],
            attribution_text=FDC_CITATION,
            publication_status="approved",
            rights_notes="Public domain (CC0 1.0); 'No permission is needed for their use'. Cite FoodData Central.",
        ))
    session.flush()


def units_by_code(session: Session) -> dict[str, Unit]:
    return {u.code: u for u in session.scalars(select(Unit))}


def nutrients_by_fdc_id(session: Session) -> dict[int, Nutrient]:
    return {n.fdc_nutrient_id: n for n in session.scalars(select(Nutrient)) if n.fdc_nutrient_id is not None}
