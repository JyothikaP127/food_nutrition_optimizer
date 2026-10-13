"""The signed-in user's favorites and meal plan.

Every query is scoped to the user from the session cookie (app/auth/deps.py); there is no user id in any URL or body.
Recipes are addressed by their public slug and must pass the publication rules (app/recipes/visibility.py) to be
saved, planned or shown. A recipe that is not visible behaves exactly like one that doesn't exist, and a stored
favorite or planned meal whose recipe is no longer visible is never shown with that recipe's details.
"""

from datetime import date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.auth.deps import CsrfUser, CurrentUser
from app.auth.sessions import utcnow
from app.config import Settings, get_settings
from app.db import get_session
from app.models import DataSource, Recipe
from app.models.accounts import MAX_NOTE_LENGTH, MAX_PLANNED_SERVINGS, MEAL_SLOTS, FavoriteRecipe, MealPlanEntry
from app.recipes.visibility import recipe_visibility_condition, visible_recipes

router = APIRouter(prefix="/me", tags=["accounts"])
DbDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]

Slot = Literal["breakfast", "lunch", "dinner", "snacks"]
MAX_RANGE_DAYS = 31
EARLIEST, LATEST = date(2000, 1, 1), date(2100, 12, 31)
RECIPE_NOT_FOUND = "Recipe not found"


class SavedRecipe(BaseModel):
    slug: str
    title: str
    cuisine: str | None
    course: str | None
    total_minutes: int | None
    servings: int | None
    saved_at: datetime


class PlannedRecipe(BaseModel):
    slug: str
    title: str
    servings: int | None = Field(description="The recipe's own serving count")


class PlanEntry(BaseModel):
    date: date
    slot: Slot
    note: str | None
    servings: int | None
    recipe: PlannedRecipe | None
    recipe_unavailable: bool = Field(description="True if a recipe was planned but can no longer be shown")


class PlanEntryUpdate(BaseModel):
    note: str | None = Field(default=None, max_length=MAX_NOTE_LENGTH)
    recipe_slug: str | None = Field(default=None, max_length=200)
    servings: int | None = Field(default=None, ge=1, le=MAX_PLANNED_SERVINGS)

    @model_validator(mode="after")
    def has_content(self) -> "PlanEntryUpdate":
        self.note = (self.note or "").strip() or None
        if self.note is None and not self.recipe_slug:
            raise ValueError("Enter a meal or choose a recipe")
        return self


def _visible_recipe(db: Session, settings: Settings, slug: str) -> Recipe:
    recipe = db.scalars(visible_recipes(settings).where(Recipe.slug == slug)).one_or_none()
    if recipe is None:
        raise HTTPException(status_code=404, detail=RECIPE_NOT_FOUND)
    return recipe


def _check_date(day: date) -> date:
    if not EARLIEST <= day <= LATEST:
        raise HTTPException(status_code=422, detail="Date out of range")
    return day


# --- Favorites ----------------------------------------------------------------------------------------------------

@router.get("/favorites", response_model=list[SavedRecipe])
def list_favorites(signed_in: CurrentUser, db: DbDep, settings: SettingsDep) -> list[SavedRecipe]:
    rows = db.execute(
        select(FavoriteRecipe.created_at, Recipe)
        .join(Recipe, Recipe.id == FavoriteRecipe.recipe_id)
        .join(DataSource, Recipe.data_source_id == DataSource.id)
        .where(FavoriteRecipe.user_id == signed_in.user.id, recipe_visibility_condition(settings))
        .order_by(FavoriteRecipe.created_at.desc(), FavoriteRecipe.id.desc())
    ).all()
    return [
        SavedRecipe(slug=r.slug, title=r.title, cuisine=r.cuisine.name if r.cuisine else None,
                    course=r.course.name if r.course else None, total_minutes=r.total_minutes, servings=r.servings,
                    saved_at=saved)
        for saved, r in rows
    ]


@router.put("/favorites/{slug}", status_code=204)
def add_favorite(slug: str, signed_in: CsrfUser, db: DbDep, settings: SettingsDep) -> Response:
    recipe = _visible_recipe(db, settings, slug)
    db.execute(insert(FavoriteRecipe).values(user_id=signed_in.user.id, recipe_id=recipe.id, created_at=utcnow())
               .on_conflict_do_nothing(index_elements=[FavoriteRecipe.user_id, FavoriteRecipe.recipe_id]))
    db.commit()
    return Response(status_code=204)


@router.delete("/favorites/{slug}", status_code=204)
def remove_favorite(slug: str, signed_in: CsrfUser, db: DbDep) -> Response:
    # Always 204: removing works even if the recipe is no longer visible, and reveals nothing about other recipes.
    recipe_ids = select(Recipe.id).where(Recipe.slug == slug).scalar_subquery()
    db.execute(delete(FavoriteRecipe).where(FavoriteRecipe.user_id == signed_in.user.id, FavoriteRecipe.recipe_id == recipe_ids))
    db.commit()
    return Response(status_code=204)


# --- Meal plan ----------------------------------------------------------------------------------------------------

def _entry_out(entry: MealPlanEntry, visible_ids: set[int]) -> PlanEntry:
    shown = entry.recipe if entry.recipe_id in visible_ids else None
    return PlanEntry(
        date=entry.plan_date, slot=entry.slot, note=entry.note, servings=entry.servings,  # type: ignore[arg-type]
        recipe=PlannedRecipe(slug=shown.slug, title=shown.title, servings=shown.servings) if shown else None,
        recipe_unavailable=entry.recipe_id is not None and shown is None,
    )


def _visible_ids(db: Session, settings: Settings, ids: set[int]) -> set[int]:
    if not ids:
        return set()
    return set(db.scalars(visible_recipes(settings).with_only_columns(Recipe.id).where(Recipe.id.in_(ids))))


@router.get("/meal-plan", response_model=list[PlanEntry])
def get_meal_plan(
    signed_in: CurrentUser, db: DbDep, settings: SettingsDep,
    start: Annotated[date, Query()], end: Annotated[date, Query()],
) -> list[PlanEntry]:
    _check_date(start)
    _check_date(end)
    if end < start or (end - start) > timedelta(days=MAX_RANGE_DAYS - 1):
        raise HTTPException(status_code=422, detail=f"Choose a range of 1 to {MAX_RANGE_DAYS} days")
    entries = list(db.scalars(
        select(MealPlanEntry)
        .where(MealPlanEntry.user_id == signed_in.user.id, MealPlanEntry.plan_date.between(start, end))
        .order_by(MealPlanEntry.plan_date, MealPlanEntry.slot)
    ))
    visible = _visible_ids(db, settings, {e.recipe_id for e in entries if e.recipe_id is not None})
    return [_entry_out(e, visible) for e in entries]


@router.put("/meal-plan/{day}/{slot}", response_model=PlanEntry)
def set_meal(day: date, slot: Slot, body: PlanEntryUpdate, signed_in: CsrfUser, db: DbDep, settings: SettingsDep) -> PlanEntry:
    _check_date(day)
    recipe = _visible_recipe(db, settings, body.recipe_slug) if body.recipe_slug else None
    values = {"note": body.note, "servings": body.servings, "recipe_id": recipe.id if recipe else None}
    stmt = insert(MealPlanEntry).values(user_id=signed_in.user.id, plan_date=day, slot=slot, **values)
    db.execute(stmt.on_conflict_do_update(
        index_elements=[MealPlanEntry.user_id, MealPlanEntry.plan_date, MealPlanEntry.slot],
        set_={**values, "updated_at": utcnow()},
    ))
    db.commit()
    entry = db.scalars(select(MealPlanEntry).where(
        MealPlanEntry.user_id == signed_in.user.id, MealPlanEntry.plan_date == day, MealPlanEntry.slot == slot
    )).one()
    return _entry_out(entry, {recipe.id} if recipe else set())


@router.delete("/meal-plan/{day}/{slot}", status_code=204)
def clear_meal(day: date, slot: Slot, signed_in: CsrfUser, db: DbDep) -> Response:
    db.execute(delete(MealPlanEntry).where(
        MealPlanEntry.user_id == signed_in.user.id, MealPlanEntry.plan_date == day, MealPlanEntry.slot == slot
    ))
    db.commit()
    return Response(status_code=204)


@router.delete("/meal-plan", status_code=204)
def clear_range(
    signed_in: CsrfUser, db: DbDep, start: Annotated[date, Query()], end: Annotated[date, Query()],
) -> Response:
    if end < start or (end - start) > timedelta(days=MAX_RANGE_DAYS - 1):
        raise HTTPException(status_code=422, detail=f"Choose a range of 1 to {MAX_RANGE_DAYS} days")
    db.execute(delete(MealPlanEntry).where(
        MealPlanEntry.user_id == signed_in.user.id, MealPlanEntry.plan_date.between(start, end)
    ))
    db.commit()
    return Response(status_code=204)


assert set(Slot.__args__) == set(MEAL_SLOTS)  # type: ignore[attr-defined]  # API and database agree
