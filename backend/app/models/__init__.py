"""SQLAlchemy models. Importing this package registers every table on Base.metadata (used by Alembic)."""

from app.models.accounts import FavoriteRecipe, MealPlanEntry, UserAccount, UserSession
from app.models.base import Base
from app.models.ingredients import Ingredient, IngredientAlias, IngredientFoodMapping
from app.models.nutrition import Food, FoodNutrient, FoodPortion, Nutrient, Unit
from app.models.recipes import Course, Cuisine, DietTag, Recipe, RecipeDietTag, RecipeIngredient, RecipeInstruction
from app.models.sources import DataSource, DataSourceRelease, SourcePermissionReview

__all__ = [
    "Base",
    "Course",
    "FavoriteRecipe",
    "Cuisine",
    "DataSource",
    "DataSourceRelease",
    "DietTag",
    "Food",
    "FoodNutrient",
    "FoodPortion",
    "Ingredient",
    "IngredientAlias",
    "IngredientFoodMapping",
    "MealPlanEntry",
    "Nutrient",
    "Recipe",
    "RecipeDietTag",
    "RecipeIngredient",
    "RecipeInstruction",
    "SourcePermissionReview",
    "Unit",
    "UserAccount",
    "UserSession",
]
