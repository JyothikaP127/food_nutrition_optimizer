"""Ingredient-based recipe search over VISIBLE recipes only (see app/recipes/visibility.py).

For each candidate recipe, REQUIRED (non-optional) ingredient lines are classified:
  * matched       - the line's catalogue ingredient is one the user has
  * missing       - the line's catalogue ingredient is one the user does not have
  * pantry staple - a configured staple (Settings.pantry_staples, default water and salt): assumed to be
                    available, so it is never missing and doesn't count as matched either; it is
                    reported separately as an assumed staple
  * unrecognized  - the line isn't linked to a catalogue ingredient (it can't be compared)
Optional lines are ignored entirely. A recipe qualifies only if at least one REQUIRED, non-staple
ingredient matches what the user has; an optional line or a staple alone never qualifies a recipe.
Ranking, in order:
  1. fewest missing ingredients
  2. most matched ingredients (so 5 of 5 ranks above 1 of 1)
  3. fewest unrecognized lines (recipes we can assess more fully come first)
  4. title (stable order)
coverage = matched / (matched + missing) is returned with every result.
All counts are returned, so the order is explainable. Unrecognized lines never count as missing or matched.
"""

from dataclasses import dataclass

from sqlalchemy import Select, and_, exists, func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import Course, Cuisine, DataSource, DietTag, Ingredient, Recipe, RecipeDietTag, RecipeIngredient
from app.recipes.visibility import recipe_visibility_condition


@dataclass(frozen=True)
class SearchFilters:
    cuisine: str | None = None  # cuisine name; includes its sub-cuisines (e.g. South Indian -> Kerala)
    diets: tuple[str, ...] = ()  # diet tag codes; all must apply
    max_minutes: int | None = None  # total time; recipes without a total time are excluded when set
    course: str | None = None


@dataclass
class RecipeMatch:
    recipe_id: int
    slug: str
    title: str
    cuisine: str | None
    course: str | None
    total_minutes: int | None
    servings: int | None
    matched: list[str]
    missing: list[str]
    unrecognized_lines: int
    assumed_staples: list[str]

    @property
    def coverage(self) -> float:
        known = len(self.matched) + len(self.missing)
        return len(self.matched) / known if known else 0.0


def cuisine_ids_including_children(session: Session, name: str) -> list[int]:
    root = session.scalars(select(Cuisine.id).where(func.lower(Cuisine.name) == name.strip().lower())).one_or_none()
    if root is None:
        return []
    ids, frontier = [root], [root]
    while frontier:  # cuisine trees are shallow (Indian > South Indian > Kerala)
        frontier = list(session.scalars(select(Cuisine.id).where(Cuisine.parent_id.in_(frontier))))
        ids.extend(frontier)
    return ids


def filtered_visible_recipes(session: Session, settings: Settings, filters: SearchFilters) -> Select[tuple[int]]:
    stmt = select(Recipe.id).join(DataSource, Recipe.data_source_id == DataSource.id).where(recipe_visibility_condition(settings))
    if filters.cuisine:
        stmt = stmt.where(Recipe.cuisine_id.in_(cuisine_ids_including_children(session, filters.cuisine) or [-1]))
    if filters.course:
        stmt = stmt.join(Course, Recipe.course_id == Course.id).where(func.lower(Course.name) == filters.course.strip().lower())
    if filters.max_minutes is not None:
        stmt = stmt.where(Recipe.total_minutes.is_not(None), Recipe.total_minutes <= filters.max_minutes)
    for code in filters.diets:
        stmt = stmt.where(
            exists().where(
                and_(RecipeDietTag.recipe_id == Recipe.id, RecipeDietTag.diet_tag_id == DietTag.id, DietTag.code == code)
            )
        )
    return stmt


def staple_ingredient_ids(session: Session, names: list[str]) -> set[int]:
    """Catalogue ids for the configured pantry-staple names (names not in the catalogue are ignored)."""
    if not names:
        return set()
    return set(session.scalars(select(Ingredient.id).where(Ingredient.name.in_(names))))


def search_recipes(
    session: Session, settings: Settings, ingredient_ids: set[int], filters: SearchFilters, limit: int, offset: int,
    staple_ids: set[int] | None = None,
) -> tuple[list[RecipeMatch], int]:
    """Return (page of ranked matches, total number of matching recipes)."""
    staples = staple_ids or set()
    qualifying = ingredient_ids - staples  # a staple the user typed can't qualify a recipe on its own
    if not qualifying:
        return [], 0
    candidates = filtered_visible_recipes(session, settings, filters).subquery()
    required = RecipeIngredient.is_optional.is_(False)
    rows = session.execute(
        select(RecipeIngredient.recipe_id, RecipeIngredient.ingredient_id)
        .where(RecipeIngredient.recipe_id.in_(select(candidates.c.id)), required)
        .where(
            RecipeIngredient.recipe_id.in_(
                # qualify only through a REQUIRED line (an optional line alone must not qualify a recipe)
                select(RecipeIngredient.recipe_id).where(RecipeIngredient.ingredient_id.in_(qualifying), required)
            )
        )
    ).all()
    per_recipe: dict[int, tuple[set[int], int]] = {}
    for recipe_id, iid in rows:
        ids, unrec = per_recipe.get(recipe_id, (set(), 0))
        if iid is None:
            unrec += 1
        else:
            ids.add(iid)
        per_recipe[recipe_id] = (ids, unrec)
    if not per_recipe:
        return [], 0

    names = dict(session.execute(select(Ingredient.id, Ingredient.name)).all())
    scored = []
    for recipe_id, (ids, unrec) in per_recipe.items():
        assumed = ids & staples
        matched, missing = (ids & ingredient_ids) - staples, ids - ingredient_ids - staples
        if not matched:  # defensive: never return a recipe with no genuinely matched ingredient
            continue
        scored.append((len(missing), -len(matched), unrec, recipe_id, matched, missing, unrec, assumed))
    if not scored:
        return [], 0
    recipes = {
        r.id: r for r in session.scalars(select(Recipe).where(Recipe.id.in_([s[3] for s in scored])))
    }
    scored.sort(key=lambda s: (s[0], s[1], s[2], recipes[s[3]].title.lower()))  # see module docstring
    page = scored[offset : offset + limit]
    results = []
    for _, _, _, recipe_id, matched, missing, unrec, assumed in page:
        r = recipes[recipe_id]
        results.append(RecipeMatch(
            recipe_id=r.id, slug=r.slug, title=r.title, cuisine=r.cuisine.name if r.cuisine else None,
            course=r.course.name if r.course else None, total_minutes=r.total_minutes, servings=r.servings,
            matched=sorted(names[i] for i in matched), missing=sorted(names[i] for i in missing), unrecognized_lines=unrec,
            assumed_staples=sorted(names[i] for i in assumed),
        ))
    return results, len(scored)


def available_filters(session: Session, settings: Settings) -> dict[str, list[tuple[str, str, int]]]:
    """Cuisines, courses and diet tags that actually occur among visible recipes, with counts."""
    visible = select(Recipe.id).join(DataSource, Recipe.data_source_id == DataSource.id).where(
        recipe_visibility_condition(settings)
    ).subquery()
    cuisines = session.execute(
        select(Cuisine.name, func.count()).join(Recipe, Recipe.cuisine_id == Cuisine.id)
        .where(Recipe.id.in_(select(visible.c.id))).group_by(Cuisine.name).order_by(func.count().desc(), Cuisine.name)
    ).all()
    courses = session.execute(
        select(Course.name, func.count()).join(Recipe, Recipe.course_id == Course.id)
        .where(Recipe.id.in_(select(visible.c.id))).group_by(Course.name).order_by(func.count().desc(), Course.name)
    ).all()
    diets = session.execute(
        select(DietTag.code, DietTag.name, func.count()).join(RecipeDietTag, RecipeDietTag.diet_tag_id == DietTag.id)
        .where(RecipeDietTag.recipe_id.in_(select(visible.c.id))).group_by(DietTag.code, DietTag.name)
        .order_by(func.count().desc(), DietTag.code)
    ).all()
    return {
        "cuisines": [(n, n, c) for n, c in cuisines],
        "courses": [(n, n, c) for n, c in courses],
        "diets": [(code, name, c) for code, name, c in diets],
    }
