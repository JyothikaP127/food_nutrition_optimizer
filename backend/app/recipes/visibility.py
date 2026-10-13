"""Which recipes may be shown. Every recipe query for the public site must go through this.

Production: a recipe is visible only if the recipe is 'approved', its source is 'approved', AND the source's
permission review is 'verified' (app/sources.py; the database also refuses an approved recipe source without a
verified permission). Anything else (pending, unreviewed, rejected, unknown) is invisible everywhere: search,
detail, nutrition, favorites and meal plans all use this condition.
Development (ALLOW_UNAPPROVED_RECIPE_SOURCES=true): 'pending_review' content is also visible for local
evaluation, but never 'excluded' content and never a source whose permission was 'rejected'. The setting is
rejected unless ENVIRONMENT is development or test, and always on Render (see app/config.py).
"""

from sqlalchemy import Select, and_, select
from sqlalchemy.sql.elements import ColumnElement

from app.config import Settings
from app.models import DataSource, Recipe


def recipe_visibility_condition(settings: Settings) -> ColumnElement[bool]:
    if settings.allow_unapproved_recipe_sources:
        return and_(
            Recipe.publication_status != "excluded",
            DataSource.publication_status != "excluded",
            DataSource.permission_status != "rejected",
        )
    return and_(
        Recipe.publication_status == "approved",
        DataSource.publication_status == "approved",
        DataSource.permission_status == "verified",
    )


def visible_recipes(settings: Settings) -> Select[tuple[Recipe]]:
    return select(Recipe).join(DataSource, Recipe.data_source_id == DataSource.id).where(
        recipe_visibility_condition(settings)
    )
