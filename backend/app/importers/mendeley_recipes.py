"""LOCAL EVALUATION ONLY: import the "6000+ Indian Food Recipes Dataset" (Mendeley Data).

Rights status: UNRESOLVED. The dataset is labelled CC BY 4.0 by its uploader, but it was web-crawled
from Archana's Kitchen, whose terms say the content is copyright, for personal non-commercial use only,
and must not be copied or published without express written consent. Until redistribution rights are
verified, this importer:
  * refuses to run unless ENVIRONMENT is development/test AND the database host is local
  * stores the source and every recipe as 'pending_review' (never 'approved'), and never overrides a
    status that was changed by hand (e.g. to 'excluded')
Pending recipes are hidden unless ALLOW_UNAPPROVED_RECIPE_SOURCES=true (rejected in production).

Usage (from backend/):
    python -m app.importers.mendeley_recipes [--file data/raw/mendeley_indian_recipes/IndianFoodDatasetCSV.csv]

Re-running is safe: recipes are keyed by (source, Srno). Each recipe's ingredient lines, steps and
diet tags are rebuilt from the file on every run.
"""

import argparse
import csv
import re
import sys
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.config import BACKEND_DIR, Settings, get_settings
from app.db import assert_well_formed_url, create_db_engine
from app.importers.fdc import sha256_of
from app.models import (
    Course, Cuisine, DataSource, DataSourceRelease, DietTag, Recipe, RecipeDietTag, RecipeIngredient, RecipeInstruction,
)
from app.recipes.parsing import parse_ingredient_line, split_ingredient_list
from app.reference_data import seed_reference_data, units_by_code

SOURCE_CODE = "mendeley_indian_recipes"
DEFAULT_FILE = BACKEND_DIR / "data" / "raw" / "mendeley_indian_recipes" / "IndianFoodDatasetCSV.csv"
# Published by Mendeley Data's public API for IndianFoodDatasetCSV.csv, version 1.
EXPECTED_SHA256 = "273f8d45f41aca9af0396dda07af137c68c7387a1506992904144b944c4346be"
SOURCE_URL = "https://data.mendeley.com/datasets/xsphgmmh7b/1"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}

SOURCE_RECORD = dict(
    code=SOURCE_CODE,
    name="6000+ Indian Food Recipes Dataset (Mendeley Data)",
    kind="recipes",
    publisher="Kanishka Jain via Mendeley Data; recipes originally from Archana's Kitchen (archanaskitchen.com)",
    homepage_url=SOURCE_URL,
    license_name="CC BY 4.0 as labelled by the uploader. Provenance UNRESOLVED (see rights_notes)",
    license_url="https://creativecommons.org/licenses/by/4.0/",
    attribution_text=(
        "Jain, Kanishka (2020), “6000+ Indian Food Recipes Dataset”, Mendeley Data, V1, "
        "doi: 10.17632/xsphgmmh7b.1. Recipes originally published on Archana's Kitchen (archanaskitchen.com)."
    ),
    rights_notes=(
        "Dataset states it was 'created using Archana's Kitchen Website' by web crawling; Hindi entries were "
        "machine-translated (googletrans). Archana's Kitchen terms (posted 21 Aug 2014): content is protected by "
        "copyright and for 'sole, personal and non-commercial use only'; 'no copying, publication, or commercial "
        "exploitation ... without Our express written consent'. The uploader's CC BY label cannot grant rights the "
        "uploader did not hold. Do not publish until written permission from Archana's Kitchen (or equivalent "
        "legal clearance) is obtained."
    ),
)

# Mendeley 'Diet' values -> our diet tag codes (as stated by the source, not verified by us).
DIET_TAGS = {
    "Vegetarian": ["vegetarian"],
    "Vegan": ["vegan"],
    "Eggetarian": ["eggetarian"],
    "Non Vegeterian": ["non_vegetarian"],
    "High Protein Vegetarian": ["high_protein", "vegetarian"],
    "High Protein Non Vegetarian": ["high_protein", "non_vegetarian"],
    "Gluten Free": ["gluten_free"],
    "Diabetic Friendly": ["diabetic_friendly"],
    "No Onion No Garlic (Sattvic)": ["no_onion_no_garlic"],
    "Sugar Free Diet": ["sugar_free"],
}
DIET_TAG_NAMES = {
    "vegetarian": "Vegetarian", "vegan": "Vegan", "eggetarian": "Eggetarian", "non_vegetarian": "Non-vegetarian",
    "high_protein": "High protein", "gluten_free": "Gluten-free", "diabetic_friendly": "Diabetic friendly (source claim)",
    "no_onion_no_garlic": "No onion, no garlic", "sugar_free": "Sugar-free (source claim)",
}
SOUTH_INDIAN_REGIONS = {
    "South Indian", "Kerala", "Tamil Nadu", "Karnataka", "Coastal Karnataka", "North Karnataka", "South Karnataka",
    "Andhra", "Chettinad", "Udupi", "Mangalorean", "Hyderabadi",
}


class RefusedTarget(RuntimeError):
    pass


def assert_local_evaluation_target(settings: Settings, url: str) -> None:
    if settings.environment not in ("development", "test"):
        raise RefusedTarget(f"Refusing to import unresolved-rights recipes with ENVIRONMENT={settings.environment}")
    assert_well_formed_url(url)
    host = make_url(url).host or ""
    if host not in LOCAL_HOSTS:
        raise RefusedTarget("Refusing to import unresolved-rights recipes into a non-local database host")


def normalise_cuisine(raw: str) -> str:
    name = raw.replace("﻿", "").strip()
    return re.sub(r"\s+Recipes$", "", name).strip() or "Unknown"


def slugify(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")[:80] or "recipe"


def _int_or_none(value: str, minimum: int) -> int | None:
    value = (value or "").strip()
    return int(value) if value.isdigit() and int(value) >= minimum else None


def _split_steps(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"\r?\n+", text or "") if s.strip()]


@dataclass
class EvaluationReport:
    recipes: int = 0
    ingredient_lines: int = 0
    parsed: int = 0
    partial: int = 0
    unparsed: int = 0
    lines_with_grams: int = 0
    instructions: int = 0


def _get_or_create(session: Session, model: type, lookup: dict, **extra: object) -> int:  # type: ignore[type-arg]
    stmt = insert(model).values(**lookup, **extra).on_conflict_do_nothing()
    session.execute(stmt)
    return session.scalars(select(model.id).filter_by(**lookup)).one()  # type: ignore[attr-defined]


def import_mendeley(session: Session, path: Path) -> EvaluationReport:
    digest = sha256_of(path)
    if digest != EXPECTED_SHA256:
        raise ValueError(f"Checksum mismatch for {path.name}: {digest} (expected {EXPECTED_SHA256})")
    seed_reference_data(session)
    unit_ids = {code: u.id for code, u in units_by_code(session).items()}

    stmt = insert(DataSource).values(**SOURCE_RECORD, publication_status="pending_review")
    session.execute(stmt.on_conflict_do_update(  # publication_status is deliberately NOT updated
        index_elements=[DataSource.code], set_={k: stmt.excluded[k] for k in SOURCE_RECORD if k != "code"}
    ))
    source_id = session.scalars(select(DataSource.id).where(DataSource.code == SOURCE_CODE)).one()
    rel = insert(DataSourceRelease).values(
        data_source_id=source_id, version="V1", source_url=SOURCE_URL, file_name=path.name,
        file_size_bytes=path.stat().st_size, sha256=digest,
        downloaded_at=datetime.fromtimestamp(path.stat().st_mtime, UTC), imported_at=datetime.now(UTC),
    )
    release_id = session.execute(rel.on_conflict_do_update(
        index_elements=[DataSourceRelease.data_source_id, DataSourceRelease.version],
        set_={k: rel.excluded[k] for k in ("file_name", "file_size_bytes", "sha256", "downloaded_at", "imported_at")},
    ).returning(DataSourceRelease.id)).scalar_one()

    indian_id = _get_or_create(session, Cuisine, {"name": "Indian"})
    south_id = _get_or_create(session, Cuisine, {"name": "South Indian"}, parent_id=indian_id)
    diet_ids = {code: _get_or_create(session, DietTag, {"code": code}, name=name) for code, name in DIET_TAG_NAMES.items()}
    cuisine_ids: dict[str, int] = {}
    course_ids: dict[str, int] = {}
    report = EvaluationReport()

    with path.open(encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            cuisine = normalise_cuisine(row["Cuisine"])
            if cuisine not in cuisine_ids:
                parent = None if cuisine in ("Indian", "South Indian") else (south_id if cuisine in SOUTH_INDIAN_REGIONS else None)
                cuisine_ids[cuisine] = _get_or_create(session, Cuisine, {"name": cuisine}, parent_id=parent)
            course = row["Course"].strip() or "Unknown"
            if course not in course_ids:
                course_ids[course] = _get_or_create(session, Course, {"name": course})

            srno = row["Srno"].strip()
            title = row["TranslatedRecipeName"].strip() or row["RecipeName"].strip()
            values = dict(
                data_source_id=source_id, release_id=release_id, source_recipe_id=srno, source_url=row["URL"].strip() or None,
                attribution_text=f"Recipe from Archana's Kitchen ({row['URL'].strip()}), via the 6000+ Indian Food Recipes "
                                 "Dataset (Mendeley Data, doi:10.17632/xsphgmmh7b.1). Translated fields machine-translated.",
                slug=f"{slugify(title)}-mendeley-{srno}", title=title, cuisine_id=cuisine_ids[cuisine],
                course_id=course_ids[course], servings=_int_or_none(row["Servings"], 1),
                prep_minutes=_int_or_none(row["PrepTimeInMins"], 0), cook_minutes=_int_or_none(row["CookTimeInMins"], 0),
                total_minutes=_int_or_none(row["TotalTimeInMins"], 0),
            )
            ins = insert(Recipe).values(**values, publication_status="pending_review")
            recipe_id = session.execute(ins.on_conflict_do_update(  # publication_status is deliberately NOT updated
                index_elements=[Recipe.data_source_id, Recipe.source_recipe_id],
                set_={k: ins.excluded[k] for k in values if k not in ("data_source_id", "source_recipe_id")},
            ).returning(Recipe.id)).scalar_one()

            for model in (RecipeIngredient, RecipeInstruction, RecipeDietTag):
                session.execute(delete(model).where(model.recipe_id == recipe_id))

            lines = []
            for position, text in enumerate(split_ingredient_list(row["TranslatedIngredients"]), start=1):
                p = parse_ingredient_line(text)
                grams = p.grams
                lines.append(dict(
                    recipe_id=recipe_id, position=position, original_text=p.original_text, quantity=p.quantity,
                    quantity_max=p.quantity_max, unit_text=p.unit_text, unit_id=unit_ids.get(p.unit_code) if p.unit_code else None,
                    ingredient_text=p.name, preparation=p.preparation, is_optional=p.is_optional, parse_status=p.parse_status,
                    grams=grams, grams_method="mass_unit" if grams is not None else None,
                ))
                setattr(report, p.parse_status, getattr(report, p.parse_status) + 1)
                report.lines_with_grams += grams is not None
            if lines:
                session.execute(insert(RecipeIngredient), lines)
            steps = [dict(recipe_id=recipe_id, step_number=i, text=t)
                     for i, t in enumerate(_split_steps(row["TranslatedInstructions"]), start=1)]
            if steps:
                session.execute(insert(RecipeInstruction), steps)
            tags = {code for code in DIET_TAGS.get(row["Diet"].strip(), [])}
            if tags:
                session.execute(insert(RecipeDietTag), [dict(recipe_id=recipe_id, diet_tag_id=diet_ids[c], basis="source") for c in tags])
            report.recipes += 1
            report.ingredient_lines += len(lines)
            report.instructions += len(steps)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Import the Mendeley Indian recipes dataset for LOCAL evaluation only.")
    parser.add_argument("--file", type=Path, default=DEFAULT_FILE)
    args = parser.parse_args(argv)
    settings = get_settings()
    url = settings.effective_migration_url
    if not url:
        print("Set MIGRATION_DATABASE_URL or DATABASE_URL first.", file=sys.stderr)
        return 2
    try:
        assert_local_evaluation_target(settings, url)
    except RefusedTarget as exc:
        print(exc, file=sys.stderr)
        return 3
    if not args.file.exists():
        print(f"Missing {args.file}. Download it from {SOURCE_URL} (see docs).", file=sys.stderr)
        return 2
    engine = create_db_engine(url)
    try:
        with Session(engine) as session, session.begin():
            r = import_mendeley(session, args.file)
    finally:
        engine.dispose()
    print(f"{r.recipes} recipes, {r.instructions} steps, {r.ingredient_lines} ingredient lines: "
          f"{r.parsed} parsed, {r.partial} partial, {r.unparsed} unparsed, {r.lines_with_grams} with exact grams. "
          "Status: pending_review (hidden unless ALLOW_UNAPPROVED_RECIPE_SOURCES=true).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
