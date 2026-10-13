"""Which recipes may be shown. Every recipe query for the public site must go through this.

Production: a recipe is visible only if BOTH its source and the recipe itself are 'approved'.
Development (ALLOW_UNAPPROVED_RECIPE_SOURCES=true): 'pending_review' content is also visible for
local evaluation. 'excluded' content is never visible. The setting is rejected unless ENVIRONMENT is
development or test (see app/config.py).
"""

from sqlalchemy import Select, and_, select
from sqlalchemy.sql.elements import ColumnElement

from app.config import Settings
from app.models import DataSource, Recipe


def recipe_visibility_condition(settings: Settings) -> ColumnElement[bool]:
    if settings.allow_unapproved_recipe_sources:
        return and_(Recipe.publication_status != "excluded", DataSource.publication_status != "excluded")
    return and_(Recipe.publication_status == "approved", DataSource.publication_status == "approved")


def visible_recipes(settings: Settings) -> Select[tuple[Recipe]]:
    return select(Recipe).join(DataSource, Recipe.data_source_id == DataSource.id).where(
        recipe_visibility_condition(settings)
    )
