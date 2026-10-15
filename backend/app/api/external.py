"""External recipes: TheMealDB search and detail, and AI-generated suggestions from Gemini.

Nothing here touches the stored recipe collection or its publication gate (app/recipes/visibility.py): these
recipes are fetched or generated per request, never stored, and always labelled with their origin.
Rate limits: search -> "search" group, detail -> "lookup", generation -> its own strict "ai" group (app/security.py).
"""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.recipes import nutrition_response
from app.api.schemas import (
    AiIngredientLine,
    AiRecipe,
    AiRecipeRequest,
    AiRecipesResponse,
    ExternalIngredientLine,
    ExternalRecipeDetail,
    ExternalRecipeSummary,
    MealDbSearchResponse,
    RecipeNutritionResponse,
)
from app.config import Settings, get_settings
from app.db import get_session
from app.providers.gemini import GeminiClient, InvalidIngredients, clean_ingredients
from app.providers.http import ProviderError
from app.providers.mealdb import ATTRIBUTION, MAX_QUERY_INGREDIENTS, MEAL_PAGE, MealDbClient
from app.recipes.adhoc import AdhocLine, adhoc_nutrition, build_lines

router = APIRouter(tags=["external recipes"])
log = logging.getLogger("app.providers")

AI_NOTICE = ("AI-generated suggestions from Google Gemini. They are not verified or tested, and are not copied from "
             "an existing source. Check ingredients, allergens and cooking times yourself.")
MEALDB_MESSAGES = {
    "timeout": "TheMealDB took too long to answer. Please try again.",
    "quota": "TheMealDB is limiting requests right now. Please try again shortly.",
}
GEMINI_ERRORS: dict[str, tuple[int, str]] = {
    "not_configured": (503, "AI recipe generation isn't set up on this server."),
    "quota": (503, "The free AI quota is used up for now. Please try again later; existing recipes still work."),
    "auth": (503, "AI recipe generation isn't available right now (the server's AI key was not accepted)."),
    "timeout": (504, "The AI service took too long to answer. Please try again."),
    "blocked": (422, "The AI service declined this request. Try different ingredients."),
    "bad_response": (502, "The AI service returned an answer we couldn't use. Please try again."),
    "unavailable": (503, "The AI service is unavailable right now. Please try again shortly."),
}

SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_mealdb_client(settings: SettingsDep) -> MealDbClient:
    return MealDbClient(settings.mealdb_api_key, settings.mealdb_timeout_seconds)


def get_gemini_client(settings: SettingsDep) -> GeminiClient:
    key = settings.gemini_api_key.get_secret_value() if settings.gemini_api_key else None
    return GeminiClient(key, settings.gemini_model, settings.gemini_timeout_seconds)


def _provider_failed(provider: str, exc: ProviderError) -> None:
    # Kind and status only: never URLs, headers, keys or provider bodies.
    log.warning("provider_error", extra={"fields": {"provider": provider, "kind": exc.kind, "status": exc.status}})


def _clean(terms: list[str], limit: int) -> list[str]:
    try:
        cleaned = clean_ingredients(terms)
    except InvalidIngredients as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    if len(cleaned) > limit:
        raise HTTPException(status_code=422, detail=f"Use at most {limit} ingredients.")
    return cleaned


def _nutrition(session: Session, slug: str, lines: list[AdhocLine], servings: int | None,
               note: str) -> RecipeNutritionResponse | None:
    """Nutrition is an extra: if it can't be calculated right now the recipe is still shown (nutrition = null)."""
    try:
        return nutrition_response(slug, adhoc_nutrition(session, lines, servings), (note,))
    except SQLAlchemyError:
        log.warning("adhoc_nutrition_unavailable", extra={"fields": {"slug": slug}})
        return None


def _lines(session: Session, texts: list[str]) -> list[AdhocLine]:
    try:
        return build_lines(session, texts)
    except SQLAlchemyError:
        return []


@router.get("/mealdb/search", response_model=MealDbSearchResponse)
def mealdb_search(
    client: Annotated[MealDbClient, Depends(get_mealdb_client)],
    ingredient: Annotated[list[str], Query(max_length=MAX_QUERY_INGREDIENTS)] = [],  # noqa: B006 (FastAPI query list)
    q: Annotated[str | None, Query(max_length=60)] = None,
) -> MealDbSearchResponse:
    terms = _clean(ingredient, MAX_QUERY_INGREDIENTS) if any(t.strip() for t in ingredient) else []
    name = " ".join(q.split()) if q else None
    if not terms and not name:
        raise HTTPException(status_code=422, detail="Add at least one ingredient or a recipe name.")
    try:
        ranked = client.search(terms, name)
    except ProviderError as exc:
        _provider_failed("themealdb", exc)
        raise HTTPException(status_code=503, detail=MEALDB_MESSAGES.get(
            exc.kind, "TheMealDB is unavailable right now. Please try again shortly.")) from None
    return MealDbSearchResponse(
        query_ingredients=terms, name=name, attribution=ATTRIBUTION,
        full_matches=sum(1 for r in ranked if terms and len(r.matched) == len(terms)),
        results=[
            ExternalRecipeSummary(
                id=r.meal.id, title=r.meal.title, image_url=r.meal.image_url, category=r.meal.category,
                area=r.meal.area, matched_ingredients=[t for t in terms if t in r.matched],
                provider_url=MEAL_PAGE.format(id=r.meal.id),
            )
            for r in ranked
        ],
    )


@router.get("/mealdb/recipes/{meal_id}", response_model=ExternalRecipeDetail)
def mealdb_recipe(meal_id: str, session: SessionDep,
                  client: Annotated[MealDbClient, Depends(get_mealdb_client)]) -> ExternalRecipeDetail:
    if not meal_id.isdigit() or len(meal_id) > 12:
        raise HTTPException(status_code=404, detail="Recipe not found")
    try:
        meal = client.lookup(meal_id)
    except ProviderError as exc:
        _provider_failed("themealdb", exc)
        raise HTTPException(status_code=503, detail=MEALDB_MESSAGES.get(
            exc.kind, "TheMealDB is unavailable right now. Please try again shortly.")) from None
    if meal is None:
        raise HTTPException(status_code=404, detail="Recipe not found")
    lines = _lines(session, [i.line for i in meal.ingredients])
    matched = {ln.position: ln.ingredient_name for ln in lines}
    return ExternalRecipeDetail(
        id=meal.id, title=meal.title, category=meal.category, area=meal.area, image_url=meal.image_url,
        tags=list(meal.tags), instructions=list(meal.instructions), source_url=meal.source_url,
        youtube_url=meal.youtube_url, provider_url=meal.provider_url, attribution=ATTRIBUTION,
        ingredients=[
            ExternalIngredientLine(position=i, text=ing.line, name=ing.name, measure=ing.measure, ingredient=matched.get(i))
            for i, ing in enumerate(meal.ingredients, start=1)
        ],
        nutrition=_nutrition(session, f"themealdb-{meal.id}", lines, None,
                             "TheMealDB doesn't state servings, so values are for the whole recipe.") if lines else None,
    )


@router.post("/ai/recipes", response_model=AiRecipesResponse)
def generate_recipes(body: AiRecipeRequest, session: SessionDep,
                     client: Annotated[GeminiClient, Depends(get_gemini_client)]) -> AiRecipesResponse:
    ingredients = _clean(body.ingredients, 10)
    try:
        recipes = client.generate(ingredients, body.count)
    except ProviderError as exc:
        _provider_failed("gemini", exc)
        status, message = GEMINI_ERRORS.get(exc.kind, GEMINI_ERRORS["unavailable"])
        raise HTTPException(status_code=status, detail=message) from None
    result = []
    for n, recipe in enumerate(recipes, start=1):
        lines = _lines(session, [i.line for i in recipe.ingredients])
        matched = {ln.position: ln.ingredient_name for ln in lines}
        result.append(AiRecipe(
            id=f"ai-{n}", title=recipe.title, cuisine=recipe.cuisine, servings=recipe.servings,
            prep_minutes=recipe.prep_minutes, cook_minutes=recipe.cook_minutes, instructions=recipe.instructions,
            ingredients=[AiIngredientLine(position=i, text=ing.line, ingredient=matched.get(i))
                         for i, ing in enumerate(recipe.ingredients, start=1)],
            nutrition=_nutrition(session, f"ai-{n}", lines, recipe.servings,
                                 "Quantities come from an AI-generated recipe, so these values are rough estimates.") if lines else None,
        ))
    return AiRecipesResponse(model=client.model, notice=AI_NOTICE, recipes=result)
