"""Builds tiny FDC-shaped CSV archives for tests.

These rows are TEST FIXTURES with obviously fake descriptions and numbers. They exist only inside
test temp directories and the per-run test schema, and never in a real database.
"""

import csv
import io
import zipfile
from pathlib import Path

PREFIX = "FoodData_Central_test_fixture"

DEFAULT_FOODS = [
    # fdc_id, data_type, description, category id, publication date
    ("900001", "sr_legacy_food", "FIXTURE food with energy 1008", "1", "2019-04-01"),
    ("900002", "sr_legacy_food", "FIXTURE food missing energy", "1", "2019-04-01"),
    ("900003", "sample_food", "FIXTURE lab sample (must be skipped)", "1", "2019-04-01"),
]
DEFAULT_NUTRIENTS = [
    # id, fdc_id, nutrient_id, amount, derivation_id
    ("1", "900001", "1008", "123.0", "1"),
    ("2", "900001", "1003", "4.5", ""),
    ("3", "900001", "1005", "-0.25", ""),   # negative carbohydrate-by-difference, as FDC publishes
    ("4", "900001", "1062", "515", ""),     # kJ: not imported
    ("5", "900002", "1003", "", ""),        # blank amount: no row stored
    ("6", "900002", "1004", "7.12345678", ""),  # 8 decimal places, as in Foundation Foods
    ("7", "900003", "1008", "999", ""),     # belongs to a skipped sample food
]
DEFAULT_PORTIONS = [
    # id, fdc_id, seq_num, amount, measure_unit_id, portion_description, modifier, gram_weight
    ("11", "900001", "1", "1", "9999", "", "cup, chopped", "91"),
    ("12", "900001", "2", "1", "9999", "", "serving", "34"),
    ("13", "900002", "1", "2", "1000", "", "", "30"),
    ("14", "900002", "2", "1", "9999", "", "oz", "0"),  # zero gram weight: skipped
]


def build_fdc_zip(path: Path, foods=DEFAULT_FOODS, nutrients=DEFAULT_NUTRIENTS, portions=DEFAULT_PORTIONS) -> Path:  # type: ignore[no-untyped-def]
    tables = {
        "food_category.csv": (["id", "code", "description"], [("1", "0100", "Fixture category")]),
        "measure_unit.csv": (["id", "name"], [("1000", "cup"), ("9999", "undetermined")]),
        "food.csv": (["fdc_id", "data_type", "description", "food_category_id", "publication_date"], foods),
        "food_nutrient.csv": (["id", "fdc_id", "nutrient_id", "amount", "derivation_id"], nutrients),
        "food_portion.csv": (
            ["id", "fdc_id", "seq_num", "amount", "measure_unit_id", "portion_description", "modifier", "gram_weight"],
            portions,
        ),
    }
    with zipfile.ZipFile(path, "w") as zf:
        for name, (header, rows) in tables.items():
            buf = io.StringIO()
            writer = csv.writer(buf, quoting=csv.QUOTE_ALL, lineterminator="\n")
            writer.writerow(header)
            writer.writerows(rows)
            zf.writestr(f"{PREFIX}/{name}", buf.getvalue())
    return path
