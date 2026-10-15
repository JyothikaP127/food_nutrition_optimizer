"""Response models for the recipe, ingredient and food APIs."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field


class IngredientSuggestion(BaseModel):
    name: str
    matched_term: str  # the name or alias that matched the query
    has_verified_nutrition: bool


class RecipeSummary(BaseModel):
    slug: str
    title: str
    cuisine: str | None
    course: str | None
    total_minutes: int | None
    servings: int | None
    matched_ingredients: list[str]
    missing_ingredients: list[str]
    unrecognized_lines: int = Field(description="Ingredient lines that couldn't be compared (not in the ingredient catalogue)")
    coverage: float = Field(description="matched / (matched + missing), 0..1")
    assumed_staples: list[str] = Field(
        default_factory=list, description="Pantry staples in the recipe (e.g. water, salt): assumed available, never counted as missing"
    )


class RecipeSearchResponse(BaseModel):
    query_ingredients: list[str]  # recognised input terms, normalised
    unrecognized_terms: list[str]  # input terms not in the catalogue (ignored for matching)
    total: int
    limit: int
    offset: int
    results: list[RecipeSummary]
    public_recipe_count: int = Field(description="Recipes visible to this deployment (0 means none are published yet)")


class FilterOption(BaseModel):
    value: str
    label: str
    count: int


class RecipeFiltersResponse(BaseModel):
    cuisines: list[FilterOption]
    courses: list[FilterOption]
    diets: list[FilterOption]


class IngredientLine(BaseModel):
    position: int
    text: str
    quantity: float | None
    quantity_max: float | None
    unit: str | None
    name: str | None
    preparation: str | None
    optional: bool
    ingredient: str | None  # catalogue ingredient, if linked


class RecipeSource(BaseModel):
    name: str
    url: str | None
    attribution: str
    license: str
    license_url: str | None = None


class RecipeDetail(BaseModel):
    slug: str
    title: str
    description: str | None
    cuisine: str | None
    course: str | None
    servings: int | None
    prep_minutes: int | None
    cook_minutes: int | None
    total_minutes: int | None
    diet_tags: list[str]
    ingredients: list[IngredientLine]
    instructions: list[str]
    source: RecipeSource


class NutrientValue(BaseModel):
    key: str
    label: str
    unit: str
    total: float | None
    per_serving: float | None
    status: Literal["complete", "partial", "unavailable"]
    coverage: float = Field(description="Share of considered ingredient lines whose contribution is known, 0..1")
    estimated: bool = Field(
        description="True if household measures (cup, tbsp, clove...) were converted with USDA portion weights"
    )


class NutritionLine(BaseModel):
    position: int
    text: str
    grams: float | None
    grams_method: Literal["mass_unit", "fdc_portion", "fdc_portion_scaled"] | None
    basis: str | None = Field(default=None, description='How the grams were obtained, e.g. "USDA portion: 1 clove = 3 g"')
    food: str | None
    status: str


class RecipeNutritionResponse(BaseModel):
    slug: str
    recipe_servings: int | None
    servings: int | None
    nutrients: list[NutrientValue]
    lines: list[NutritionLine]
    sources: list[str]
    notes: list[str]


class FoodSummary(BaseModel):
    id: int
    description: str
    category: str | None
    source: str


class FoodNutritionResponse(BaseModel):
    id: int
    description: str
    grams: float
    source: str
    citation: str
    energy_method: str | None
    nutrients: list[NutrientValue]


# --- External recipes: TheMealDB (existing recipes) and Gemini (AI-generated suggestions) -------------------------

class ExternalRecipeSummary(BaseModel):
    provider: Literal["themealdb"] = "themealdb"
    id: str
    title: str
    image_url: str | None
    category: str | None
    area: str | None
    matched_ingredients: list[str] = Field(description="The user's ingredients this recipe was found under")
    provider_url: str


class MealDbSearchResponse(BaseModel):
    query_ingredients: list[str]
    name: str | None
    results: list[ExternalRecipeSummary]
    full_matches: int = Field(description="Results that use every query ingredient")
    attribution: str


class ExternalIngredientLine(BaseModel):
    position: int
    text: str
    name: str
    measure: str | None
    ingredient: str | None = Field(description="The catalogue ingredient it matched, if any (used for nutrition)")


class ExternalRecipeDetail(BaseModel):
    provider: Literal["themealdb"] = "themealdb"
    id: str
    title: str
    category: str | None
    area: str | None
    image_url: str | None
    tags: list[str]
    ingredients: list[ExternalIngredientLine]
    instructions: list[str]
    source_url: str | None
    youtube_url: str | None
    provider_url: str
    attribution: str
    nutrition: RecipeNutritionResponse | None = Field(description="Null if nutrition couldn't be calculated right now")


class AiRecipeRequest(BaseModel):
    ingredients: list[Annotated[str, Field(max_length=40)]] = Field(min_length=1, max_length=10)
    count: int = Field(default=3, ge=1, le=3)


class AiIngredientLine(BaseModel):
    position: int
    text: str
    ingredient: str | None


class AiRecipe(BaseModel):
    id: str
    title: str
    cuisine: str | None
    servings: int | None
    prep_minutes: int | None
    cook_minutes: int | None
    ingredients: list[AiIngredientLine]
    instructions: list[str]
    nutrition: RecipeNutritionResponse | None


class AiRecipesResponse(BaseModel):
    label: Literal["AI-generated"] = "AI-generated"
    provider: Literal["gemini"] = "gemini"
    model: str
    notice: str
    recipes: list[AiRecipe]
