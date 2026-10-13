"""Documented rules for choosing one value when a source reports a nutrient in several ways.

Energy (kcal). FDC reports energy with different methods that are NOT interchangeable
(in Foundation Foods 2026-04 they differ by a median of 2.2% and up to 25.8% for the same food,
e.g. raw broccoli: 31 kcal [1008] vs 39 kcal [2047]). The app shows one value per food, chosen as:
    1. energy_kcal                    (FDC 1008, the value SR Legacy reports for every food)
    2. energy_atwater_specific_kcal   (FDC 2048, food-specific Atwater factors)
    3. energy_atwater_general_kcal    (FDC 2047, general 4-4-9 factors)
and always reports WHICH one was used. If none is present, energy is unknown (never estimated).

Sugars. FDC id 1063 is "Sugars, Total" in Foundation Foods but "Sugars, Total NLEA" in SR Legacy,
while id 2000 is "Sugars, Total" in SR Legacy. So the total-sugars id depends on the source dataset.
"""

from decimal import Decimal

ENERGY_PRIORITY = ("energy_kcal", "energy_atwater_specific_kcal", "energy_atwater_general_kcal")

TOTAL_SUGARS_CODE_BY_SOURCE = {
    "usda_fdc_foundation": "sugars_fdc_1063_g",
    "usda_fdc_sr_legacy": "sugars_fdc_2000_g",
}


def select_energy_kcal(values: dict[str, Decimal]) -> tuple[Decimal, str] | None:
    """Return (kcal per 100 g, nutrient code used), or None if no energy value exists."""
    for code in ENERGY_PRIORITY:
        if code in values:
            return values[code], code
    return None


def select_total_sugars(source_code: str, values: dict[str, Decimal]) -> tuple[Decimal, str] | None:
    code = TOTAL_SUGARS_CODE_BY_SOURCE.get(source_code)
    if code is None or code not in values:
        return None
    return values[code], code
