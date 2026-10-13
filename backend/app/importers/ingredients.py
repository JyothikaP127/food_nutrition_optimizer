"""Load the curated ingredient catalogue (app/ingredient_catalog.py) into the database.

Usage (from backend/, after the USDA import):
    python -m app.importers.ingredients

For every catalogue entry:
  * the ingredient and its aliases are inserted (re-running changes nothing)
  * a mapped entry gets a 'verified' ingredient_food_mapping, but only if the FDC food exists AND its
    description equals the pinned description exactly. Otherwise the whole load is aborted.
  * an unresolved entry gets no verified mapping. A verified mapping this catalogue created earlier but no
    longer lists is demoted to 'rejected', so it can't be used for nutrition.
  * aliases of a catalogue ingredient that the catalogue no longer lists are removed
  * a `proposed` FDC food (same existence and description checks) gets a 'proposed' mapping
    (verified_by "proposed by catalog <version>", verified_at NULL), which nutrition never uses. A proposal this
    catalogue made earlier but no longer lists is withdrawn (status 'rejected').
Mappings created by other means (verified_by not starting with "catalog indian-ingredients-" or
"proposed by catalog indian-ingredients-") are never touched.
"""

import sys
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import create_db_engine
from app.ingredient_catalog import CATALOG, CATALOG_FAMILY, CATALOG_VERSION, CatalogEntry, FdcRef
from app.models import DataSource, Food, Ingredient, IngredientAlias, IngredientFoodMapping


class CatalogError(RuntimeError):
    pass


@dataclass
class LoadReport:
    ingredients: int = 0
    aliases: int = 0
    verified_mappings: int = 0
    proposed_mappings: int = 0
    aliases_removed: int = 0
    unresolved: int = 0
    demoted: int = 0
    withdrawn: int = 0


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
        if entry.proposed is not None and entry.proposed == entry.fdc:
            raise CatalogError(f"{entry.name!r}: the proposed food is already the verified one")


def _resolve_food(session: Session, name: str, ref: FdcRef | None) -> int | None:
    """The database id of the referenced FDC food, after checking it exists with exactly the pinned description."""
    if ref is None:
        return None
    food = session.scalars(
        select(Food).join(DataSource, Food.data_source_id == DataSource.id).where(
            DataSource.code == ref.source_code, Food.source_food_id == ref.fdc_id
        )
    ).one_or_none()
    if food is None:
        raise CatalogError(f"{name!r}: FDC food {ref.fdc_id} not found (run the USDA import first)")
    if food.description != ref.description:
        raise CatalogError(f"{name!r}: FDC {ref.fdc_id} is {food.description!r}, expected {ref.description!r}")
    return food.id


def load_catalog(session: Session, entries: tuple[CatalogEntry, ...] = CATALOG) -> LoadReport:
    validate_catalog(entries)
    report = LoadReport()
    now = datetime.now(UTC)
    verified_by = f"catalog {CATALOG_VERSION}"
    # The catalogue owns the aliases of its ingredients: an alias it no longer lists is removed first, so it can
    # move to another entry (e.g. "kashmiri chilli powder" in v3). Re-link afterwards with
    # `python -m app.importers.link_ingredients --refresh`.
    listed = {entry.name: set(entry.aliases) for entry in entries}
    for alias in session.scalars(
        select(IngredientAlias).join(Ingredient, Ingredient.id == IngredientAlias.ingredient_id).where(Ingredient.name.in_(listed))
    ):
        if alias.alias not in listed[alias.ingredient.name]:
            session.delete(alias)
            report.aliases_removed += 1
    session.flush()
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

        target_food_id = _resolve_food(session, entry.name, entry.fdc)
        proposed_food_id = _resolve_food(session, entry.name, entry.proposed)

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

        # Withdraw this catalogue's earlier proposals that the entry no longer makes.
        for mapping in session.scalars(
            select(IngredientFoodMapping).where(
                IngredientFoodMapping.ingredient_id == ingredient.id,
                IngredientFoodMapping.status == "proposed",
                IngredientFoodMapping.verified_by.like(f"proposed by catalog {CATALOG_FAMILY}%"),
                # an approved proposal (now the verified food) is upgraded below, not withdrawn
                IngredientFoodMapping.food_id.not_in((proposed_food_id or -1, target_food_id or -1)),
            )
        ):
            mapping.status = "rejected"
            mapping.rationale = f"{mapping.rationale} [proposal withdrawn by {CATALOG_VERSION} on {now.date()}]"
            report.withdrawn += 1
        session.flush()

        if proposed_food_id is not None:
            prop = insert(IngredientFoodMapping).values(
                ingredient_id=ingredient.id, food_id=proposed_food_id, status="proposed", rationale=entry.rationale,
                verified_by=f"proposed by {verified_by}", verified_at=None,
            )
            session.execute(prop.on_conflict_do_update(
                index_elements=[IngredientFoodMapping.ingredient_id, IngredientFoodMapping.food_id],
                set_={"rationale": prop.excluded.rationale, "verified_by": prop.excluded.verified_by},
                # only this catalogue's own proposals are refreshed: never a verified mapping or someone else's decision
                where=IngredientFoodMapping.verified_by.like(f"proposed by catalog {CATALOG_FAMILY}%"),
            ))
            session.execute(  # re-proposing an earlier withdrawn proposal makes it a proposal again
                update(IngredientFoodMapping).where(
                    IngredientFoodMapping.ingredient_id == ingredient.id, IngredientFoodMapping.food_id == proposed_food_id,
                    IngredientFoodMapping.status == "rejected",
                    IngredientFoodMapping.verified_by.like(f"proposed by catalog {CATALOG_FAMILY}%"),
                ).values(status="proposed")
            )
            report.proposed_mappings += 1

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
          f"{r.proposed_mappings} proposed (awaiting review, not used for nutrition), {r.unresolved} without a verified "
          f"mapping, {r.demoted} earlier mappings demoted, {r.withdrawn} earlier proposals withdrawn, "
          f"{r.aliases_removed} aliases removed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
