"""Ingredient matching and USDA nutrition for recipes that are not stored (TheMealDB, AI-generated suggestions).

Each line is parsed with the same parser and linked with the same exact catalogue matching as stored recipes, then
`calculate_recipe_nutrition` runs unchanged. Nothing is written to the database. Lines that can't be quantified or
matched stay uncounted, so totals are reported as partial (never as zero).
"""

from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Ingredient, Unit
from app.nutrition.calculator import RecipeNutrition, calculate_recipe_nutrition
from app.recipes.linking import candidate_terms, term_index
from app.recipes.parsing import parse_ingredient_line
from app.reference_data import units_by_code


@dataclass
class AdhocLine:
    """The attributes of RecipeIngredient that the nutrition calculator reads."""
    position: int
    original_text: str
    ingredient_id: int | None
    is_optional: bool
    quantity: Decimal | None
    quantity_max: Decimal | None
    unit: Unit | None
    grams: Decimal | None
    grams_method: str | None
    ingredient_name: str | None = None


@dataclass
class AdhocRecipe:
    servings: int | None
    ingredients: list[AdhocLine] = field(default_factory=list)


def build_lines(session: Session, texts: list[str]) -> list[AdhocLine]:
    index = term_index(session)
    units = units_by_code(session)
    names = dict(session.execute(select(Ingredient.id, Ingredient.name)).all())
    lines = []
    for position, text in enumerate(texts, start=1):
        p = parse_ingredient_line(text)
        iid = next((index[c] for c in candidate_terms(p.name or "") if c in index), None)
        lines.append(AdhocLine(
            position=position, original_text=p.original_text, ingredient_id=iid, is_optional=p.is_optional,
            quantity=p.quantity, quantity_max=p.quantity_max, unit=units.get(p.unit_code) if p.unit_code else None,
            grams=p.grams, grams_method="mass_unit" if p.grams is not None else None,
            ingredient_name=names.get(iid) if iid is not None else None,
        ))
    return lines


def adhoc_nutrition(session: Session, lines: list[AdhocLine], servings: int | None,
                    requested_servings: int | None = None) -> RecipeNutrition:
    return calculate_recipe_nutrition(session, AdhocRecipe(servings, lines), requested_servings)  # type: ignore[arg-type]
