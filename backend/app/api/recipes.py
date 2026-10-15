"""Recipe search, detail and nutrition endpoints. Every query goes through the visibility rule."""

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.schemas import (
    FilterOption,
    IngredientLine,
    NutrientValue,
    NutritionLine,
    RecipeDetail,
    RecipeFiltersResponse,
    RecipeNutritionResponse,
    RecipeSearchResponse,
    RecipeSource,
    RecipeSummary,
)
from app.config import Settings, get_settings
from app.db import get_session
from app.models import Ingredient, Recipe
from app.nutrition.calculator import RecipeNutrition, calculate_recipe_nutrition
from app.recipes.linking import resolve_terms, term_index
from app.recipes.matching import SearchFilters, available_filters, search_recipes, staple_ingredient_ids
from app.recipes.visibility import visible_recipes

router = APIRouter(prefix="/recipes", tags=["recipes"])

SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]

MAX_QUERY_INGREDIENTS = 20
MAX_DIET_FILTERS = 10
MAX_DIET_LENGTH = 40
DIET_DESCRIPTION = (
    f"Diet tag code (repeatable, all must apply; at most {MAX_DIET_FILTERS} values of at most {MAX_DIET_LENGTH} characters)"
)


def _round(value: Decimal | None, places: int = 1) -> float | None:
    return None if value is None else round(float(value), places)


def _visible_recipe_or_404(session: Session, settings: Settings, slug: str) -> Recipe:
    recipe = session.scalars(visible_recipes(settings).where(Recipe.slug == slug)).one_or_none()
    if recipe is None:  # also for recipes that exist but aren't published: don't reveal them
        raise HTTPException(status_code=404, detail="Recipe not found")
    return recipe


@router.get("/search", response_model=RecipeSearchResponse)
def search(
    session: SessionDep,
    settings: SettingsDep,
    ingredient: Annotated[list[str], Query(description="Ingredient you have (repeat the parameter)")] = [],  # noqa: B006
    cuisine: Annotated[str | None, Query(max_length=80)] = None,
    course: Annotated[str | None, Query(max_length=80)] = None,
    diet: Annotated[list[str], Query(description=DIET_DESCRIPTION)] = [],  # noqa: B006
    max_minutes: Annotated[int | None, Query(ge=1, le=24 * 60)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> RecipeSearchResponse:
    terms = [t for t in ingredient if t.strip()]
    if len(terms) > MAX_QUERY_INGREDIENTS:
        raise HTTPException(status_code=422, detail=f"At most {MAX_QUERY_INGREDIENTS} ingredients per search")
    if any(len(t) > 80 for t in terms):
        raise HTTPException(status_code=422, detail="Ingredient names must be at most 80 characters")
    if len(diet) > MAX_DIET_FILTERS:
        raise HTTPException(status_code=422, detail=f"At most {MAX_DIET_FILTERS} diet filters per search")
    if any(len(d) > MAX_DIET_LENGTH for d in diet):
        raise HTTPException(status_code=422, detail=f"Diet filter values must be at most {MAX_DIET_LENGTH} characters")
    resolved, unknown = resolve_terms(terms, term_index(session))
    filters = SearchFilters(cuisine=cuisine, course=course, diets=tuple(diet), max_minutes=max_minutes)
    staples = staple_ingredient_ids(session, settings.pantry_staples)
    matches, total = search_recipes(session, settings, set(resolved.values()), filters, limit, offset, staples)
    public_count = session.scalar(select(func.count()).select_from(visible_recipes(settings).subquery())) or 0
    return RecipeSearchResponse(
        query_ingredients=list(resolved), unrecognized_terms=unknown, total=total, limit=limit, offset=offset,
        public_recipe_count=public_count,
        results=[
            RecipeSummary(
                slug=m.slug, title=m.title, cuisine=m.cuisine, course=m.course, total_minutes=m.total_minutes,
                servings=m.servings, matched_ingredients=m.matched, missing_ingredients=m.missing,
                unrecognized_lines=m.unrecognized_lines, coverage=round(m.coverage, 3),
                assumed_staples=m.assumed_staples,
            )
            for m in matches
        ],
    )


@router.get("/filters", response_model=RecipeFiltersResponse)
def filters(session: SessionDep, settings: SettingsDep) -> RecipeFiltersResponse:
    data = available_filters(session, settings)
    return RecipeFiltersResponse(**{
        k: [FilterOption(value=v, label=label, count=c) for v, label, c in rows] for k, rows in data.items()
    })


@router.get("/{slug}", response_model=RecipeDetail)
def recipe_detail(slug: str, session: SessionDep, settings: SettingsDep) -> RecipeDetail:
    r = _visible_recipe_or_404(session, settings, slug)
    names = dict(session.execute(select(Ingredient.id, Ingredient.name)).all())
    return RecipeDetail(
        slug=r.slug, title=r.title, description=r.description, cuisine=r.cuisine.name if r.cuisine else None,
        course=r.course.name if r.course else None, servings=r.servings, prep_minutes=r.prep_minutes,
        cook_minutes=r.cook_minutes, total_minutes=r.total_minutes,
        diet_tags=sorted(t.diet_tag.name for t in r.diet_tags),
        ingredients=[
            IngredientLine(
                position=ln.position, text=ln.original_text, quantity=_round(ln.quantity, 4),
                quantity_max=_round(ln.quantity_max, 4), unit=ln.unit.code if ln.unit else None, name=ln.ingredient_text,
                preparation=ln.preparation, optional=ln.is_optional,
                ingredient=names.get(ln.ingredient_id) if ln.ingredient_id else None,
            )
            for ln in r.ingredients
        ],
        instructions=[s.text for s in r.instructions],
        source=RecipeSource(
            name=r.data_source.name, url=r.source_url, attribution=r.attribution_text or r.data_source.attribution_text,
            license=r.data_source.license_name, license_url=r.data_source.license_url,
        ),
    )


@router.get("/{slug}/nutrition", response_model=RecipeNutritionResponse)
def recipe_nutrition(
    slug: str, session: SessionDep, settings: SettingsDep,
    servings: Annotated[int | None, Query(ge=1, le=50)] = None,
) -> RecipeNutritionResponse:
    r = _visible_recipe_or_404(session, settings, slug)
    return nutrition_response(r.slug, calculate_recipe_nutrition(session, r, servings))


def nutrition_response(slug: str, result: RecipeNutrition, extra_notes: tuple[str, ...] = ()) -> RecipeNutritionResponse:
    """The API form of a nutrition result, for stored recipes and for external ones (app/api/external.py)."""
    notes = ["Values are calculated from USDA FoodData Central for ingredients with a verified food match."]
    if any(n.status != "complete" for n in result.nutrients):
        notes.append("Some ingredients couldn't be quantified or matched, so affected totals are partial (see coverage).")
    if any(n.estimated for n in result.nutrients):
        notes.append("Household measures (cup, tbsp, tsp) were converted with USDA portion weights, so these values are estimates.")
    if result.recipe_servings is None:
        notes.append("The recipe doesn't state its number of servings, so per-serving values aren't available.")
    notes.extend(extra_notes)
    return RecipeNutritionResponse(
        slug=slug, recipe_servings=result.recipe_servings, servings=result.requested_servings,
        nutrients=[
            NutrientValue(
                key=n.key, label=n.label, unit=n.unit, total=_round(n.total, 0 if n.unit == "kcal" else 1),
                per_serving=_round(n.per_serving, 0 if n.unit == "kcal" else 1), status=n.status,  # type: ignore[arg-type]
                coverage=round(n.coverage, 3), estimated=n.estimated,
            )
            for n in result.nutrients
        ],
        lines=[
            NutritionLine(position=ln.position, text=ln.original_text, grams=_round(ln.grams, 1),
                          grams_method=ln.grams_method, basis=ln.basis, food=ln.food_description,  # type: ignore[arg-type]
                          status=ln.reason)
            for ln in result.lines
        ],
        sources=result.sources,
        notes=notes,
    )
