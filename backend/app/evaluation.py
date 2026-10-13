"""Repeatable coverage measurement for ingredient linking and recipe nutrition (LOCAL evaluation only).

Usage (from backend/):
    python -m app.evaluation                       # default: 500 recipes, seed 20261013
    python -m app.evaluation --sample 500 --seed 20261013 --include-proposed

Method (keep it fixed so before/after numbers are comparable):
  * Population: every recipe in the local database (visibility rules are deliberately bypassed: this reads
    unapproved evaluation data, so the command refuses non-local hosts and non-development environments).
  * Linking rate: lines whose parsed ingredient name links to a catalogue ingredient, over all lines that have a
    parsed ingredient name (and, separately, over all lines).
  * Nutrition: a fixed random sample (`random.Random(seed).sample(sorted recipe ids, n)`), each recipe calculated with
    `calculate_recipe_nutrition` at its own serving count; per nutrient, the number of recipes whose total is
    complete / partial / unavailable; per nutrient, the share of the sample's non-optional lines whose contribution
    is known (line coverage); and the reason counts for every ingredient line in the sample.
  * `--include-proposed` also counts PROPOSED (not yet approved) mappings, to estimate the effect of approving them.
    It never changes stored data and is never used by the API.
Only aggregate figures and ingredient names are printed, never recipe text.
"""

import argparse
import json
import random
import sys
from collections import Counter

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import create_db_engine
from app.importers.mendeley_recipes import RefusedTarget, assert_local_evaluation_target
from app.models import Recipe, RecipeIngredient
from app.nutrition.calculator import CORE_NUTRIENTS, calculate_recipe_nutrition

DEFAULT_SAMPLE = 500
DEFAULT_SEED = 20261013


def evaluate(session: Session, sample_size: int, seed: int, include_proposed: bool = False) -> dict[str, object]:
    total_lines = session.scalar(select(func.count()).select_from(RecipeIngredient)) or 0
    named = session.scalar(select(func.count()).where(RecipeIngredient.ingredient_text.is_not(None))) or 0
    linked = session.scalar(select(func.count()).where(RecipeIngredient.ingredient_id.is_not(None))) or 0
    unlinked_names = Counter(
        name.lower()
        for (name,) in session.execute(
            select(RecipeIngredient.ingredient_text).where(
                RecipeIngredient.ingredient_id.is_(None), RecipeIngredient.ingredient_text.is_not(None)
            )
        )
    )
    ids = sorted(session.scalars(select(Recipe.id)))
    sample = random.Random(seed).sample(ids, min(sample_size, len(ids)))
    statuses = ("verified", "proposed") if include_proposed else ("verified",)
    by_nutrient: dict[str, Counter[str]] = {key: Counter() for key, _, _ in CORE_NUTRIENTS}
    known_lines: Counter[str] = Counter()
    considered_lines = 0
    reasons: Counter[str] = Counter()
    estimated = 0
    for rid in sample:
        result = calculate_recipe_nutrition(session, session.get(Recipe, rid), mapping_statuses=statuses)
        for n in result.nutrients:
            by_nutrient[n.key][n.status] += 1
            known_lines[n.key] += n.known_lines
        considered_lines += result.nutrients[0].considered_lines
        estimated += any(n.estimated for n in result.nutrients)
        reasons.update(line.reason for line in result.lines)
        session.expunge_all()  # keep memory flat over large samples
    return {
        "method": {"sample_size": len(sample), "seed": seed, "population_recipes": len(ids), "include_proposed": include_proposed},
        "linking": {
            "lines_total": total_lines,
            "lines_with_parsed_name": named,
            "lines_linked": linked,
            "linked_share_of_named": round(linked / named, 4) if named else 0,
            "linked_share_of_all": round(linked / total_lines, 4) if total_lines else 0,
        },
        "nutrition_status_by_nutrient": {k: dict(sorted(v.items())) for k, v in by_nutrient.items()},
        "line_coverage_by_nutrient": {
            key: round(known_lines[key] / considered_lines, 4) if considered_lines else 0 for key, _, _ in CORE_NUTRIENTS
        },
        "considered_lines": considered_lines,
        "recipes_with_estimated_values": estimated,
        "line_reasons": dict(reasons.most_common()),
        "top_unlinked_names": unlinked_names.most_common(40),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure ingredient-linking and nutrition coverage (local only).")
    parser.add_argument("--sample", type=int, default=DEFAULT_SAMPLE)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--include-proposed", action="store_true")
    args = parser.parse_args(argv)
    settings = get_settings()
    url = settings.effective_migration_url
    if not url:
        print("Set DATABASE_URL first.", file=sys.stderr)
        return 2
    try:
        assert_local_evaluation_target(settings, url)
    except RefusedTarget as exc:
        print(exc, file=sys.stderr)
        return 3
    engine = create_db_engine(url)
    try:
        with Session(engine) as session:
            report = evaluate(session, args.sample, args.seed, args.include_proposed)
            session.rollback()  # read-only
    finally:
        engine.dispose()
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
