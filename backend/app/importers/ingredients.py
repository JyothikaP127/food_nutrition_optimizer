"""Load the curated ingredient catalogue (app/ingredient_catalog.py) into the database.

Usage (from backend/, after the USDA import):
    python -m app.importers.ingredients

For every catalogue entry:
  * the ingredient and its aliases are inserted (re-running changes nothing)
  * a mapped entry gets a 'verified' ingredient_food_mapping, but only if the FDC food exists AND its
    description equals the pinned description exactly. Otherwise the whole load is aborted.
  * an unresolved entry gets no verified mapping. A verified mapping this catalogue created earlier but no
    longer lists is demoted to 'rejected', so it can't be used for nutrition.
Mappings created by other means (verified_by not starting with "catalog indian-ingredients-") are never touched.
"""

import sys
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import create_db_engine
from app.ingredient_catalog import CATALOG, CATALOG_FAMILY, CATALOG_VERSION, CatalogEntry
from app.models import DataSource, Food, Ingredient, IngredientAlias, IngredientFoodMapping


class CatalogError(RuntimeError):
    pass


@dataclass
class LoadReport:
    ingredients: int = 0
    aliases: int = 0
    verified_mappings: int = 0
    unresolved: int = 0
    demoted: int = 0


def validate_catalog(entries: tuple[CatalogEntry, ...] = CATALOG) -> None:
    seen: dict[str, str] = {}
    for entry in entries:
        for term in (entry.name, *entry.aliases):
            if term != " ".join(term.lower().split()) or not term:
                raise CatalogError(f"Not normalised: {term!r}")
            if term in seen:
                raise CatalogError(f"{term!r} is used by both {seen[term]!r} and {entry.name!r}")
            seen[term] = entry.name
        if not entry.rationale.strip():
            raise CatalogError(f"{entry.name!r} needs a rationale")


def load_catalog(session: Session, entries: tuple[CatalogEntry, ...] = CATALOG) -> LoadReport:
    validate_catalog(entries)
    report = LoadReport()
    now = datetime.now(UTC)
    verified_by = f"catalog {CATALOG_VERSION}"
    for entry in entries:
        session.execute(insert(Ingredient).values(name=entry.name).on_conflict_do_nothing(index_elements=[Ingredient.name]))
        ingredient = session.scalars(select(Ingredient).where(Ingredient.name == entry.name)).one()
        report.ingredients += 1
        for alias in entry.aliases:
            existing = session.scalars(select(IngredientAlias).where(IngredientAlias.alias == alias)).one_or_none()
            if existing is None:
                session.add(IngredientAlias(ingredient_id=ingredient.id, alias=alias))
            elif existing.ingredient_id != ingredient.id:
                raise CatalogError(f"Alias {alias!r} already belongs to another ingredient")
            report.aliases += 1
        session.flush()

        target_food_id = None
        if entry.fdc is not None:
            food = session.scalars(
                select(Food).join(DataSource, Food.data_source_id == DataSource.id).where(
                    DataSource.code == entry.fdc.source_code, Food.source_food_id == entry.fdc.fdc_id
                )
            ).one_or_none()
            if food is None:
                raise CatalogError(f"{entry.name!r}: FDC food {entry.fdc.fdc_id} not found (run the USDA import first)")
            if food.description != entry.fdc.description:
                raise CatalogError(
                    f"{entry.name!r}: FDC {entry.fdc.fdc_id} is {food.description!r}, expected {entry.fdc.description!r}"
                )
            target_food_id = food.id

        # Demote this catalogue's verified mappings that no longer match the entry.
        for mapping in session.scalars(
            select(IngredientFoodMapping).where(
                IngredientFoodMapping.ingredient_id == ingredient.id,
                IngredientFoodMapping.status == "verified",
                IngredientFoodMapping.verified_by.like(f"catalog {CATALOG_FAMILY}%"),  # any version of this catalogue
                IngredientFoodMapping.food_id != (target_food_id or -1),
            )
        ):
            mapping.status, mapping.verified_at = "rejected", None
            mapping.rationale = f"{mapping.rationale} [superseded by {CATALOG_VERSION} on {now.date()}]"
            report.demoted += 1
        session.flush()

        if target_food_id is None:
            report.unresolved += 1
            continue
        stmt = insert(IngredientFoodMapping).values(
            ingredient_id=ingredient.id, food_id=target_food_id, status="verified", rationale=entry.rationale,
            verified_by=verified_by, verified_at=now,
        )
        session.execute(stmt.on_conflict_do_update(
            index_elements=[IngredientFoodMapping.ingredient_id, IngredientFoodMapping.food_id],
            # keep the original verified_at on re-runs; refresh the wording
            set_={"status": "verified", "rationale": stmt.excluded.rationale, "verified_by": stmt.excluded.verified_by,
                  "verified_at": func.coalesce(IngredientFoodMapping.verified_at, stmt.excluded.verified_at)},
        ))
        report.verified_mappings += 1
    session.flush()
    return report


def main() -> int:
    url = get_settings().effective_migration_url
    if not url:
        print("Set MIGRATION_DATABASE_URL or DATABASE_URL first.", file=sys.stderr)
        return 2
    engine = create_db_engine(url)
    try:
        with Session(engine) as session, session.begin():
            r = load_catalog(session)
    except CatalogError as exc:
        print(f"Catalogue not loaded: {exc}", file=sys.stderr)
        return 4
    finally:
        engine.dispose()
    print(f"{CATALOG_VERSION}: {r.ingredients} ingredients, {r.aliases} aliases, {r.verified_mappings} verified mappings, "
          f"{r.unresolved} unresolved, {r.demoted} earlier mappings demoted")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
