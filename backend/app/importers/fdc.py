"""Import USDA FoodData Central (Foundation Foods, SR Legacy) CSV archives.

Usage (from backend/, uses MIGRATION_DATABASE_URL or DATABASE_URL):
    python -m app.importers.fdc                      # both datasets, default file names
    python -m app.importers.fdc --dataset sr_legacy  # one dataset
    python -m app.importers.fdc --dataset foundation --file path/to/archive.zip

Checksums. Each approved archive's SHA-256 is pinned in DATASETS and checked BEFORE anything is parsed
or written; a mismatch aborts the import. This also applies to --file. The only way around it is the
explicit --allow-unverified-checksum flag, intended solely for a deliberate, reviewed archive change
(e.g. evaluating a new USDA release before pinning its hash). Its risk: data of unknown origin or a
corrupted file would be imported and would overwrite the verified values. Such an import is recorded
under the release version "<version>-unverified" with the archive's actual hash, so it stays traceable.

What is imported (and nothing else):
  * foods of the dataset's own data_type only (Foundation: 'foundation_food'; the archive's
    sample/sub-sample/acquisition records are lab provenance and are skipped)
  * the nutrient ids listed in app.reference_data.NUTRIENTS, as published, per 100 g
  * food portions (household measures with gram weights)

Re-running is safe: rows are keyed by (source, fdc_id), (food, nutrient) and (food, portion id),
so nothing is duplicated. Values are updated to the archive's content, and nutrient rows that are no
longer in the archive are removed for the imported foods.
"""

import argparse
import csv
import hashlib
import io
import re
import sys
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from sqlalchemy import delete, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import BACKEND_DIR, get_settings
from app.db import create_db_engine
from app.models import DataSource, DataSourceRelease, Food, FoodNutrient, FoodPortion
from app.reference_data import NUTRIENTS, nutrients_by_fdc_id, seed_reference_data, units_by_code

RAW_DIR = BACKEND_DIR / "data" / "raw" / "usda_fdc"
DOWNLOAD_BASE = "https://fdc.nal.usda.gov/fdc-datasets/"


@dataclass(frozen=True)
class DatasetSpec:
    key: str
    source_code: str
    data_type: str
    version: str
    file_name: str
    sha256: str  # expected SHA-256 of the approved archive (USDA publishes none; computed at download, 2026-10-13)


DATASETS = {
    "foundation": DatasetSpec(
        "foundation", "usda_fdc_foundation", "foundation_food", "2026-04-30",
        "FoodData_Central_foundation_food_csv_2026-04-30.zip",
        "70457ee9d9342f43bda2010318c85f04210c689fdeb9cd2da4c513b0e8dbc655",
    ),
    "sr_legacy": DatasetSpec(
        "sr_legacy", "usda_fdc_sr_legacy", "sr_legacy_food", "2018-04",
        "FoodData_Central_sr_legacy_food_csv_2018-04.zip",
        "b80817294b8850530aaedf2e515c02593b1824f763a0ff356e5c2081643e6fd0",
    ),
}


class ChecksumMismatchError(RuntimeError):
    pass


def verify_archive(path: Path, expected_sha256: str, *, allow_unverified: bool = False) -> tuple[str, bool]:
    """Return (actual sha256, verified). Raise ChecksumMismatchError on a mismatch unless allowed."""
    actual = sha256_of(path)
    if actual == expected_sha256.lower():
        return actual, True
    if not allow_unverified:
        raise ChecksumMismatchError(
            f"SHA-256 mismatch for {path.name}: got {actual}, expected {expected_sha256}. Nothing was imported."
        )
    return actual, False

IMPORTED_NUTRIENT_IDS = frozenset(fdc_id for fdc_id, *_ in NUTRIENTS)

# FDC measure_unit names (Foundation Foods) that map unambiguously to our unit codes.
SOURCE_UNIT_NAMES = {
    "cup": "cup", "tablespoon": "tbsp", "teaspoon": "tsp", "milliliter": "ml", "liter": "l",
    "fl oz": "fl_oz", "oz": "oz", "lb": "lb",
}
# SR Legacy portions have measure_unit 'undetermined'; the unit is the first word(s) of the modifier,
# e.g. "cup, chopped", "tbsp", "tablespoon", "oz". Only these exact leading tokens are accepted.
MODIFIER_UNIT_PATTERN = re.compile(r"^(cups?|tablespoons?|teaspoons?|tbsp|tsp|fl oz|oz|lb)\b(?!-)", re.IGNORECASE)
MODIFIER_UNIT_CODES = {
    "cup": "cup", "cups": "cup", "tablespoon": "tbsp", "tablespoons": "tbsp", "teaspoon": "tsp", "teaspoons": "tsp",
    "tbsp": "tbsp", "tsp": "tsp", "fl oz": "fl_oz", "oz": "oz", "lb": "lb",
}


@dataclass
class ParsedFood:
    fdc_id: str
    description: str
    food_category: str | None
    publication_date: date | None
    nutrients: dict[int, tuple[Decimal, str, int | None]] = field(default_factory=dict)  # fdc nutrient id -> (amount, row id, derivation)
    portions: list[dict[str, object]] = field(default_factory=list)


@dataclass
class ParsedArchive:
    foods: dict[str, ParsedFood]
    skipped_blank_amounts: int = 0


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _rows(zf: zipfile.ZipFile, name: str) -> Iterator[dict[str, str]]:
    member = next((m for m in zf.namelist() if m.rsplit("/", 1)[-1] == name), None)
    if member is None:
        raise ValueError(f"{name} not found in archive")
    with zf.open(member) as fh:
        yield from csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8", newline=""))


def _decimal(value: str) -> Decimal | None:
    if value is None or value.strip() == "":
        return None
    try:
        return Decimal(value)
    except InvalidOperation:
        return None


def _date(value: str) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def match_portion_unit(source_unit_name: str | None, modifier: str | None) -> tuple[str, str] | None:
    """Return (unit code, method) if the portion's unit can be identified unambiguously."""
    name = (source_unit_name or "").strip().lower()
    if name in SOURCE_UNIT_NAMES:
        return SOURCE_UNIT_NAMES[name], "source_measure_unit"
    if name in ("", "undetermined") and modifier:
        m = MODIFIER_UNIT_PATTERN.match(modifier.strip())
        if m:
            return MODIFIER_UNIT_CODES[m.group(1).lower()], "modifier_prefix"
    return None


def parse_archive(path: Path, data_type: str) -> ParsedArchive:
    with zipfile.ZipFile(path) as zf:
        categories = {r["id"]: r["description"] for r in _rows(zf, "food_category.csv")}
        units = {r["id"]: r["name"] for r in _rows(zf, "measure_unit.csv")}
        foods: dict[str, ParsedFood] = {}
        for r in _rows(zf, "food.csv"):
            if r["data_type"] != data_type:
                continue
            foods[r["fdc_id"]] = ParsedFood(
                fdc_id=r["fdc_id"],
                description=r["description"].strip(),
                food_category=categories.get(r.get("food_category_id", "")),
                publication_date=_date(r.get("publication_date", "")),
            )
        archive = ParsedArchive(foods=foods)
        for r in _rows(zf, "food_nutrient.csv"):
            food = foods.get(r["fdc_id"])
            if food is None or not r["nutrient_id"].isdigit() or int(r["nutrient_id"]) not in IMPORTED_NUTRIENT_IDS:
                continue
            amount = _decimal(r["amount"])
            if amount is None:
                archive.skipped_blank_amounts += 1  # missing value: no row is stored
                continue
            derivation = r.get("derivation_id") or ""
            food.nutrients[int(r["nutrient_id"])] = (amount, r["id"], int(derivation) if derivation.isdigit() else None)
        for r in _rows(zf, "food_portion.csv"):
            food = foods.get(r["fdc_id"])
            gram_weight = _decimal(r["gram_weight"])
            if food is None or gram_weight is None or gram_weight <= 0:
                continue
            amount = _decimal(r["amount"])
            food.portions.append({
                "source_portion_id": r["id"],
                "seq_num": int(r["seq_num"]) if r.get("seq_num", "").isdigit() else None,
                "amount": amount if amount and amount > 0 else None,
                "source_unit_name": units.get(r["measure_unit_id"], r["measure_unit_id"] or None),
                "modifier": (r.get("modifier") or "").strip() or None,
                "portion_description": (r.get("portion_description") or "").strip() or None,
                "gram_weight": gram_weight,
            })
    return archive


@dataclass
class ImportReport:
    dataset: str
    file_name: str
    sha256: str
    size_bytes: int
    foods: int = 0
    nutrient_values: int = 0
    stale_nutrient_values_removed: int = 0
    portions: int = 0
    portions_with_unit: int = 0
    blank_amounts_skipped: int = 0
    checksum_verified: bool = True


def import_dataset(
    session: Session, spec: DatasetSpec, path: Path, source_url: str | None = None, *, allow_unverified_checksum: bool = False
) -> ImportReport:
    # Verify first: nothing is parsed or written if the archive isn't the approved one.
    digest, verified = verify_archive(path, spec.sha256, allow_unverified=allow_unverified_checksum)
    version = spec.version if verified else f"{spec.version}-unverified"
    seed_reference_data(session)
    report = ImportReport(spec.key, path.name, digest, path.stat().st_size, checksum_verified=verified)
    parsed = parse_archive(path, spec.data_type)
    report.blank_amounts_skipped = parsed.skipped_blank_amounts

    source = session.scalars(select(DataSource).where(DataSource.code == spec.source_code)).one()
    now = datetime.now(UTC)
    release_stmt = insert(DataSourceRelease).values(
        data_source_id=source.id, version=version, source_url=source_url or DOWNLOAD_BASE + spec.file_name,
        file_name=path.name, file_size_bytes=report.size_bytes, sha256=report.sha256,
        downloaded_at=datetime.fromtimestamp(path.stat().st_mtime, UTC), imported_at=now,
    )
    release_id = session.execute(
        release_stmt.on_conflict_do_update(
            index_elements=[DataSourceRelease.data_source_id, DataSourceRelease.version],
            set_={
                k: release_stmt.excluded[k]
                for k in ("source_url", "file_name", "file_size_bytes", "sha256", "downloaded_at", "imported_at")
            },
        ).returning(DataSourceRelease.id)
    ).scalar_one()

    nutrient_ids = {fdc_id: n.id for fdc_id, n in nutrients_by_fdc_id(session).items()}
    unit_ids = {code: u.id for code, u in units_by_code(session).items()}

    food_id_by_fdc: dict[str, int] = {}
    batch = list(parsed.foods.values())
    for chunk in _chunks(batch, 2000):
        stmt = insert(Food).values([
            {"data_source_id": source.id, "release_id": release_id, "source_food_id": f.fdc_id,
             "data_type": spec.data_type, "description": f.description, "food_category": f.food_category,
             "publication_date": f.publication_date}
            for f in chunk
        ])
        stmt = stmt.on_conflict_do_update(
            index_elements=[Food.data_source_id, Food.source_food_id],
            set_={k: stmt.excluded[k] for k in ("release_id", "data_type", "description", "food_category", "publication_date")},
        ).returning(Food.source_food_id, Food.id)
        food_id_by_fdc.update({fdc_id: food_id for fdc_id, food_id in session.execute(stmt)})
    report.foods = len(food_id_by_fdc)

    nutrient_rows = [
        {"food_id": food_id_by_fdc[f.fdc_id], "nutrient_id": nutrient_ids[nid], "amount_per_100g": amount,
         "source_row_id": row_id, "source_derivation_id": derivation}
        for f in batch for nid, (amount, row_id, derivation) in f.nutrients.items()
    ]
    for chunk in _chunks(nutrient_rows, 5000):
        stmt = insert(FoodNutrient).values(chunk)
        session.execute(stmt.on_conflict_do_update(
            index_elements=[FoodNutrient.food_id, FoodNutrient.nutrient_id],
            set_={k: stmt.excluded[k] for k in ("amount_per_100g", "source_row_id", "source_derivation_id")},
        ))
    report.nutrient_values = len(nutrient_rows)

    # Remove nutrient rows of these foods that the archive no longer contains (keeps re-imports exact).
    keep = {(r["food_id"], r["nutrient_id"]) for r in nutrient_rows}
    existing = session.execute(
        select(FoodNutrient.food_id, FoodNutrient.nutrient_id).where(FoodNutrient.food_id.in_(food_id_by_fdc.values()))
    )
    stale = [(food_id, nutrient_id) for food_id, nutrient_id in existing if (food_id, nutrient_id) not in keep]
    for chunk in _chunks(stale, 5000):
        session.execute(delete(FoodNutrient).where(tuple_(FoodNutrient.food_id, FoodNutrient.nutrient_id).in_(chunk)))
    report.stale_nutrient_values_removed = len(stale)

    portion_rows = []
    for f in batch:
        for p in f.portions:
            matched = match_portion_unit(p["source_unit_name"], p["modifier"])  # type: ignore[arg-type]
            unit_id = unit_ids.get(matched[0]) if matched and p["amount"] is not None else None
            portion_rows.append({
                **p, "food_id": food_id_by_fdc[f.fdc_id],
                "unit_id": unit_id, "unit_match_method": matched[1] if unit_id else None,
            })
    for chunk in _chunks(portion_rows, 5000):
        stmt = insert(FoodPortion).values(chunk)
        session.execute(stmt.on_conflict_do_update(
            index_elements=[FoodPortion.food_id, FoodPortion.source_portion_id],
            set_={k: stmt.excluded[k] for k in ("seq_num", "amount", "source_unit_name", "modifier",
                                                 "portion_description", "gram_weight", "unit_id", "unit_match_method")},
        ))
    report.portions = len(portion_rows)
    report.portions_with_unit = sum(1 for r in portion_rows if r["unit_id"])
    return report


def _chunks(items: list, size: int) -> Iterator[list]:  # type: ignore[type-arg]
    for i in range(0, len(items), size):
        yield items[i : i + size]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Import USDA FoodData Central CSV archives.")
    parser.add_argument("--dataset", choices=sorted(DATASETS), action="append", help="default: all")
    parser.add_argument("--file", type=Path, help="archive path (only with a single --dataset); still checksum-verified")
    parser.add_argument(
        "--allow-unverified-checksum", action="store_true",
        help="RISKY: import even if the archive's SHA-256 differs from the approved one (recorded as '<version>-unverified')",
    )
    args = parser.parse_args(argv)
    keys = args.dataset or sorted(DATASETS)
    if args.file and len(keys) != 1:
        parser.error("--file needs exactly one --dataset")

    url = get_settings().effective_migration_url
    if not url:
        print("Set MIGRATION_DATABASE_URL or DATABASE_URL first (see backend/.env.example).", file=sys.stderr)
        return 2
    engine = create_db_engine(url)
    try:
        for key in keys:
            spec = DATASETS[key]
            path = args.file or RAW_DIR / spec.file_name
            if not path.exists():
                print(f"Missing {path}. Download it from {DOWNLOAD_BASE}{spec.file_name}", file=sys.stderr)
                return 2
            try:
                with Session(engine) as session, session.begin():
                    report = import_dataset(session, spec, path, allow_unverified_checksum=args.allow_unverified_checksum)
            except ChecksumMismatchError as exc:
                print(exc, file=sys.stderr)
                return 4
            if not report.checksum_verified:
                print(f"WARNING: {spec.key} imported from an UNVERIFIED archive (sha256 {report.sha256}).", file=sys.stderr)
            print(
                f"{report.dataset}: {report.foods} foods, {report.nutrient_values} nutrient values "
                f"({report.stale_nutrient_values_removed} stale removed, {report.blank_amounts_skipped} blank skipped), "
                f"{report.portions} portions ({report.portions_with_unit} with a recognised unit); "
                f"file {report.file_name} sha256 {report.sha256}"
            )
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
