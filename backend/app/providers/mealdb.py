"""TheMealDB client (https://www.themealdb.com/api.php): free v1 endpoints only.

* filter.php?i=<one ingredient>  meals that use that ingredient (id, name, thumbnail only)
* search.php?s=<name>            meals whose name matches, with full details
* lookup.php?i=<id>              one meal with full details
The multi-ingredient filter is a premium (v2) feature and is NOT used: for several ingredients we call filter.php once
per ingredient and rank the union by how many of the user's ingredients each meal appears under (ingredient overlap).

Terms (checked 2026-10-15, https://www.themealdb.com/AGENTS.md): use the official API only, never scrape the site;
credit "Recipe data and imagery: TheMealDB" and link each meal to https://www.themealdb.com/meal/{idMeal}; use the
image URL the API returns. The test key "1" is for development and educational use; publicly released apps should
use a production (supporter) key, which MEALDB_API_KEY accepts. Nothing is stored: every answer comes live.
"""

import re
from dataclasses import dataclass, field
from urllib.parse import urlencode

from app.providers.http import FetchJson, ProviderError, fetch_json

BASE_URL = "https://www.themealdb.com/api/json/v1"
MEAL_PAGE = "https://www.themealdb.com/meal/{id}"
ATTRIBUTION = "Recipe data and imagery: TheMealDB (https://www.themealdb.com/)"
MAX_QUERY_INGREDIENTS = 5
MAX_RESULTS = 24
_IMAGE_PREFIX = "https://www.themealdb.com/"
_STEP_LABEL = re.compile(r"^(step\s*)?\d+[.):]?$", re.IGNORECASE)
_SPACE_AFTER_NUMBER = re.compile(r"^(\d+(?:[./]\d+)?)(?=[a-zA-Z])")


@dataclass(frozen=True)
class MealIngredient:
    name: str
    measure: str | None

    @property
    def line(self) -> str:
        """A line our ingredient parser understands: "400 g Chicken", or "Salt - to taste" for wordy measures."""
        if not self.measure:
            return self.name
        if self.measure[0].isdigit():
            measure = _SPACE_AFTER_NUMBER.sub(r"\1 ", self.measure)  # "400g" -> "400 g"
            return f"{measure} {self.name}"
        return f"{self.name} - {self.measure}"


@dataclass(frozen=True)
class MealSummary:
    id: str
    title: str
    image_url: str | None
    category: str | None = None
    area: str | None = None


@dataclass(frozen=True)
class Meal(MealSummary):
    instructions: tuple[str, ...] = ()
    ingredients: tuple[MealIngredient, ...] = ()
    source_url: str | None = None
    youtube_url: str | None = None
    tags: tuple[str, ...] = ()

    @property
    def provider_url(self) -> str:
        return MEAL_PAGE.format(id=self.id)


@dataclass
class RankedMeal:
    meal: MealSummary
    matched: set[str] = field(default_factory=set)  # the user's ingredients this meal was found under
    name_match: bool = False


def _text(value: object, limit: int = 300) -> str | None:
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    return text[:limit] or None


def _http_url(value: object) -> str | None:
    text = _text(value, 500)
    return text if text and re.match(r"^https?://[^\s/]+\.[^\s/]+", text) else None


def _image_url(value: object) -> str | None:
    text = _text(value, 500)
    return text if text and text.startswith(_IMAGE_PREFIX) else None  # only the provider's own image host (CSP)


def _id(value: object) -> str | None:
    return value if isinstance(value, str) and value.isdigit() and len(value) <= 12 else None


def parse_summary(raw: object) -> MealSummary | None:
    if not isinstance(raw, dict):
        return None
    meal_id, title = _id(raw.get("idMeal")), _text(raw.get("strMeal"), 120)
    if meal_id is None or title is None:
        return None
    return MealSummary(meal_id, title, _image_url(raw.get("strMealThumb")), _text(raw.get("strCategory"), 60),
                       _text(raw.get("strArea"), 60))


def split_instructions(text: object) -> tuple[str, ...]:
    if not isinstance(text, str):
        return ()
    steps = [" ".join(line.split()) for line in re.split(r"\r?\n", text)]
    return tuple(s for s in steps if s and not _STEP_LABEL.match(s))[:60]


def parse_meal(raw: object) -> Meal | None:
    summary = parse_summary(raw)
    if summary is None or not isinstance(raw, dict):
        return None
    ingredients = []
    seen: set[str] = set()
    for i in range(1, 21):
        name = _text(raw.get(f"strIngredient{i}"), 80)
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        ingredients.append(MealIngredient(name, _text(raw.get(f"strMeasure{i}"), 40)))
    tags = tuple(t for t in (_text(x, 30) for x in (_text(raw.get("strTags"), 200) or "").split(",")) if t)
    return Meal(
        summary.id, summary.title, summary.image_url, summary.category, summary.area,
        instructions=split_instructions(raw.get("strInstructions")), ingredients=tuple(ingredients),
        source_url=_http_url(raw.get("strSource")), youtube_url=_http_url(raw.get("strYoutube")), tags=tags,
    )


def ingredient_variants(term: str) -> list[str]:
    """The term, then simple singular/plural forms ("potato" -> "potatoes"). Exact names only: nothing fuzzy."""
    base = " ".join(term.lower().split())
    variants = [base]
    if base.endswith("es"):
        variants.append(base[:-2])
    if base.endswith("s"):
        variants.append(base[:-1])
    else:
        variants += [base + "s", base + "es"]
    return list(dict.fromkeys(v for v in variants if v))


def _uses(meal: Meal, term: str) -> bool:
    names = [i.name.lower() for i in meal.ingredients]
    return any(v == n or f" {v}" in f" {n}" for v in ingredient_variants(term) for n in names)


class MealDbClient:
    def __init__(self, api_key: str = "1", timeout: float = 10.0, fetch: FetchJson = fetch_json) -> None:
        self.api_key, self.timeout, self.fetch = api_key, timeout, fetch

    def _meals(self, endpoint: str, **params: str) -> list[object]:
        data = self.fetch(f"{BASE_URL}/{self.api_key}/{endpoint}?{urlencode(params)}", timeout=self.timeout)
        if not isinstance(data, dict):
            raise ProviderError("bad_response")
        meals = data.get("meals")
        if meals is None or meals == "no data found":  # TheMealDB's "nothing found"
            return []
        if not isinstance(meals, list):
            raise ProviderError("bad_response")
        return meals

    def by_ingredient(self, term: str) -> list[MealSummary]:
        for variant in ingredient_variants(term):
            found = [m for m in (parse_summary(r) for r in self._meals("filter.php", i=variant.replace(" ", "_"))) if m]
            if found:
                return found
        return []

    def by_name(self, name: str) -> list[Meal]:
        return [m for m in (parse_meal(r) for r in self._meals("search.php", s=name)) if m]

    def lookup(self, meal_id: str) -> Meal | None:
        if _id(meal_id) is None:
            return None
        meals = [m for m in (parse_meal(r) for r in self._meals("lookup.php", i=meal_id)) if m]
        return meals[0] if meals else None

    def search(self, ingredients: list[str], name: str | None = None) -> list[RankedMeal]:
        """Union of the per-ingredient filters (and the name search), deduplicated by meal id and ranked by how
        many of the user's ingredients each meal uses, then name matches, then title."""
        ranked: dict[str, RankedMeal] = {}
        for term in ingredients[:MAX_QUERY_INGREDIENTS]:
            for summary in self.by_ingredient(term):
                ranked.setdefault(summary.id, RankedMeal(summary)).matched.add(term)
        if name:
            for meal in self.by_name(name):
                entry = ranked.setdefault(meal.id, RankedMeal(meal))
                entry.meal = meal  # the full record has category and area
                entry.name_match = True
                entry.matched.update(t for t in ingredients[:MAX_QUERY_INGREDIENTS] if _uses(meal, t))
        order = sorted(ranked.values(), key=lambda r: (-len(r.matched), not r.name_match, r.meal.title.lower(), r.meal.id))
        return order[:MAX_RESULTS]
