"""Check that the USDA records transcribed in tests/test_golden_nutrition.py match the local USDA import.

Usage (from backend/, after the Phase 2 USDA import; read-only):
    python -m tests.verify_golden_records
"""

import sys
from decimal import Decimal

from sqlalchemy import select

from app.config import get_settings
from app.db import create_db_engine
from app.models import DataSource, Food, FoodNutrient, FoodPortion, Nutrient
from tests.test_golden_nutrition import GOLDEN_FOODS

CORE_FDC_NUTRIENT_IDS = (1003, 1004, 1005, 1008, 1079)


def main() -> int:
    url = get_settings().database_url
    if not url:
        print("Set DATABASE_URL first.", file=sys.stderr)
        return 2
    mismatches = check(url)
    print("All golden records match the local USDA import." if not mismatches else f"{mismatches} mismatch(es).")
    return 0 if not mismatches else 1


def check(url: str) -> int:
    """Compare the transcribed golden records with the database at `url`; prints one line per food; returns mismatches."""
    engine = create_db_engine(url)
    mismatches = 0
    try:
        with engine.connect() as conn:
            for fid, (description, nutrients, portions) in GOLDEN_FOODS.items():
                food = conn.execute(
                    select(Food.id, Food.description).join(DataSource, Food.data_source_id == DataSource.id)
                    .where(DataSource.code == "usda_fdc_sr_legacy", Food.source_food_id == fid)
                ).one_or_none()
                if food is None:
                    print(f"MISSING {fid} {description}")
                    mismatches += 1
                    continue
                stored = {str(n): v for n, v in conn.execute(
                    select(Nutrient.fdc_nutrient_id, FoodNutrient.amount_per_100g)
                    .join(Nutrient, Nutrient.id == FoodNutrient.nutrient_id)
                    .where(FoodNutrient.food_id == food.id, Nutrient.fdc_nutrient_id.in_(CORE_FDC_NUTRIENT_IDS))
                )}
                stored_portions = [(str(s), a, m, g) for s, a, m, g in conn.execute(
                    select(FoodPortion.seq_num, FoodPortion.amount, FoodPortion.modifier, FoodPortion.gram_weight)
                    .where(FoodPortion.food_id == food.id).order_by(FoodPortion.seq_num)
                )]
                ok = (food.description == description
                      and stored == {k: Decimal(v) for k, v in nutrients.items()}
                      and stored_portions == [(s, Decimal(a), m, Decimal(g)) for s, a, m, g in portions])
                mismatches += not ok
                print(f"{'OK  ' if ok else 'DIFF'} {fid} {description}")
    finally:
        engine.dispose()
    return mismatches


if __name__ == "__main__":
    raise SystemExit(main())
