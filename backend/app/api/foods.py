"""Ingredient autocomplete and USDA food nutrition (approved, public-domain data)."""

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.api.schemas import FoodNutritionResponse, FoodSummary, IngredientSuggestion, NutrientValue
from app.db import get_session
from app.models import DataSource, Food, Ingredient, IngredientAlias, IngredientFoodMapping
from app.nutrition.calculator import CORE_NUTRIENTS, food_info
from app.recipes.linking import normalise_term

router = APIRouter(tags=["foods"])
SessionDep = Annotated[Session, Depends(get_session)]


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get("/ingredients", response_model=list[IngredientSuggestion])
def ingredient_suggestions(
    session: SessionDep, q: Annotated[str, Query(min_length=1, max_length=60)], limit: Annotated[int, Query(ge=1, le=25)] = 10
) -> list[IngredientSuggestion]:
    term = normalise_term(q)
    if not term:
        return []
    pattern = f"{_escape_like(term)}%"
    verified = exists().where(IngredientFoodMapping.ingredient_id == Ingredient.id, IngredientFoodMapping.status == "verified")
    rows = session.execute(
        select(Ingredient.name, Ingredient.name.label("term"), verified.label("v")).where(Ingredient.name.like(pattern, escape="\\"))
        .union_all(
            select(Ingredient.name, IngredientAlias.alias, verified)
            .join(IngredientAlias, IngredientAlias.ingredient_id == Ingredient.id)
            .where(IngredientAlias.alias.like(pattern, escape="\\"))
        )
    ).all()
    seen: dict[str, IngredientSuggestion] = {}
    for name, matched, has_v in sorted(rows, key=lambda r: (r[1] != term, len(r[1]), r[1])):
        if name not in seen:
            seen[name] = IngredientSuggestion(name=name, matched_term=matched, has_verified_nutrition=bool(has_v))
    return list(seen.values())[:limit]


@router.get("/foods/search", response_model=list[FoodSummary])
def food_search(
    session: SessionDep, q: Annotated[str, Query(min_length=2, max_length=80)], limit: Annotated[int, Query(ge=1, le=25)] = 15
) -> list[FoodSummary]:
    words = [w for w in normalise_term(q).split() if w][:6]
    if not words:
        return []
    conditions = [Food.description.ilike(f"%{_escape_like(w)}%", escape="\\") for w in words]
    rows = session.execute(
        select(Food, DataSource.code).join(DataSource, Food.data_source_id == DataSource.id)
        .where(DataSource.publication_status == "approved", *conditions)
        .order_by(func.length(Food.description), Food.description).limit(limit)
    ).all()
    return [FoodSummary(id=f.id, description=f.description, category=f.food_category, source=code) for f, code in rows]


@router.get("/foods/{food_id}/nutrition", response_model=FoodNutritionResponse)
def food_nutrition(
    food_id: int, session: SessionDep, grams: Annotated[float, Query(gt=0, le=5000)] = 100
) -> FoodNutritionResponse:
    food = session.get(Food, food_id)
    if food is None or food.data_source.publication_status != "approved":
        raise HTTPException(status_code=404, detail="Food not found")
    info = food_info(session, {food.id})[food.id]
    g = Decimal(str(grams))
    nutrients = []
    for key, label, unit in CORE_NUTRIENTS:
        value = info.values.get(key)
        amount = None if value is None else round(float(value * g / Decimal(100)), 0 if unit == "kcal" else 1)
        nutrients.append(NutrientValue(
            key=key, label=label, unit=unit, total=amount, per_serving=amount,
            status="complete" if value is not None else "unavailable", coverage=1.0 if value is not None else 0.0,
            estimated=False,
        ))
    return FoodNutritionResponse(
        id=food.id, description=food.description, grams=grams, source=food.data_source.name,
        citation=food.data_source.attribution_text, energy_method=info.energy_method, nutrients=nutrients,
    )

