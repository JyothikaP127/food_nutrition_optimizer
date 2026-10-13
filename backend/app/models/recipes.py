"""Recipes, their ingredient lines and steps, plus cuisine/course/diet vocabularies."""

from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.ingredients import Ingredient
from app.models.nutrition import FoodPortion, Unit
from app.models.sources import DataSource, DataSourceRelease


class Cuisine(Base):
    __tablename__ = "cuisine"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text, unique=True)  # e.g. 'South Indian'
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("cuisine.id", ondelete="RESTRICT"))  # e.g. 'Indian'

    parent: Mapped["Cuisine | None"] = relationship(remote_side=[id])


class Course(Base):
    __tablename__ = "course"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text, unique=True)  # e.g. 'Breakfast', 'Main Course'


class DietTag(Base):
    __tablename__ = "diet_tag"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)  # e.g. 'vegetarian'
    name: Mapped[str] = mapped_column(Text)


class Recipe(TimestampMixin, Base):
    __tablename__ = "recipe"
    __table_args__ = (
        UniqueConstraint("data_source_id", "source_recipe_id"),
        CheckConstraint("servings IS NULL OR servings > 0", name="servings_positive"),
        CheckConstraint("prep_minutes IS NULL OR prep_minutes >= 0", name="prep_non_negative"),
        CheckConstraint("cook_minutes IS NULL OR cook_minutes >= 0", name="cook_non_negative"),
        CheckConstraint("total_minutes IS NULL OR total_minutes >= 0", name="total_non_negative"),
        CheckConstraint(
            "publication_status IN ('approved', 'pending_review', 'excluded')", name="publication_status"
        ),
        CheckConstraint("btrim(title) <> ''", name="title_not_blank"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    data_source_id: Mapped[int] = mapped_column(ForeignKey("data_source.id", ondelete="RESTRICT"), index=True)
    release_id: Mapped[int | None] = mapped_column(ForeignKey("data_source_release.id", ondelete="RESTRICT"))
    source_recipe_id: Mapped[str] = mapped_column(Text)  # row number, page title + revision id, etc.
    source_url: Mapped[str | None] = mapped_column(Text)
    attribution_text: Mapped[str | None] = mapped_column(Text)  # per-recipe credit (author, page history link)
    slug: Mapped[str] = mapped_column(Text, unique=True)
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    cuisine_id: Mapped[int | None] = mapped_column(ForeignKey("cuisine.id", ondelete="RESTRICT"), index=True)
    course_id: Mapped[int | None] = mapped_column(ForeignKey("course.id", ondelete="RESTRICT"), index=True)
    servings: Mapped[int | None] = mapped_column(Integer)
    prep_minutes: Mapped[int | None] = mapped_column(Integer)
    cook_minutes: Mapped[int | None] = mapped_column(Integer)
    total_minutes: Mapped[int | None] = mapped_column(Integer)
    # Recipe-level review on top of the source's status; both must be 'approved' to publish.
    publication_status: Mapped[str] = mapped_column(String(16), default="pending_review", server_default="pending_review")

    data_source: Mapped[DataSource] = relationship()
    release: Mapped[DataSourceRelease | None] = relationship()
    cuisine: Mapped[Cuisine | None] = relationship()
    course: Mapped[Course | None] = relationship()
    ingredients: Mapped[list["RecipeIngredient"]] = relationship(
        back_populates="recipe", cascade="all, delete-orphan", order_by="RecipeIngredient.position"
    )
    instructions: Mapped[list["RecipeInstruction"]] = relationship(
        back_populates="recipe", cascade="all, delete-orphan", order_by="RecipeInstruction.step_number"
    )
    diet_tags: Mapped[list["RecipeDietTag"]] = relationship(back_populates="recipe", cascade="all, delete-orphan")


class RecipeInstruction(Base):
    __tablename__ = "recipe_instruction"
    __table_args__ = (
        UniqueConstraint("recipe_id", "step_number"),
        CheckConstraint("step_number > 0", name="step_positive"),
        CheckConstraint("btrim(text) <> ''", name="text_not_blank"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipe.id", ondelete="CASCADE"))
    step_number: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)

    recipe: Mapped[Recipe] = relationship(back_populates="instructions")


class RecipeIngredient(Base):
    """One ingredient line. The original text is always kept; parsed fields may be partly empty.

    grams is filled only by a documented method:
      * 'mass_unit'   - quantity is in a mass unit (exact factor from the unit table)
      * 'fdc_portion' - quantity is in a household unit matched to a published FDC portion
                        weight for the verified food (food_portion_id says which)
    """

    __tablename__ = "recipe_ingredient"
    __table_args__ = (
        UniqueConstraint("recipe_id", "position"),
        CheckConstraint("position > 0", name="position_positive"),
        CheckConstraint("btrim(original_text) <> ''", name="original_text_not_blank"),
        CheckConstraint("quantity IS NULL OR quantity > 0", name="quantity_positive"),
        CheckConstraint(
            "quantity_max IS NULL OR (quantity IS NOT NULL AND quantity_max >= quantity)", name="quantity_range"
        ),
        CheckConstraint("parse_status IN ('parsed', 'partial', 'unparsed')", name="parse_status"),
        CheckConstraint("grams IS NULL OR grams > 0", name="grams_positive"),
        CheckConstraint(
            "grams_method IS NULL OR grams_method IN ('mass_unit', 'fdc_portion')", name="grams_method"
        ),
        CheckConstraint("(grams IS NULL) = (grams_method IS NULL)", name="grams_has_method"),
        CheckConstraint(
            "(grams_method IS NOT DISTINCT FROM 'fdc_portion') = (food_portion_id IS NOT NULL)", name="fdc_portion_reference"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipe.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    original_text: Mapped[str] = mapped_column(Text)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    quantity_max: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    unit_text: Mapped[str | None] = mapped_column(Text)  # unit as written, e.g. 'tbsp', 'cup'
    unit_id: Mapped[int | None] = mapped_column(ForeignKey("unit.id", ondelete="RESTRICT"))
    ingredient_text: Mapped[str | None] = mapped_column(Text)  # name as written, e.g. 'Toor Dal (Split Pigeon Pea)'
    preparation: Mapped[str | None] = mapped_column(Text)  # e.g. 'finely chopped'
    is_optional: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    parse_status: Mapped[str] = mapped_column(String(16), default="unparsed", server_default="unparsed")
    ingredient_id: Mapped[int | None] = mapped_column(ForeignKey("ingredient.id", ondelete="RESTRICT"), index=True)
    grams: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    grams_method: Mapped[str | None] = mapped_column(String(16))
    food_portion_id: Mapped[int | None] = mapped_column(ForeignKey("food_portion.id", ondelete="RESTRICT"))

    recipe: Mapped[Recipe] = relationship(back_populates="ingredients")
    unit: Mapped[Unit | None] = relationship()
    ingredient: Mapped[Ingredient | None] = relationship()
    food_portion: Mapped[FoodPortion | None] = relationship()


class RecipeDietTag(Base):
    __tablename__ = "recipe_diet_tag"
    __table_args__ = (CheckConstraint("basis IN ('source', 'derived')", name="basis"),)

    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipe.id", ondelete="CASCADE"), primary_key=True)
    diet_tag_id: Mapped[int] = mapped_column(ForeignKey("diet_tag.id", ondelete="RESTRICT"), primary_key=True)
    basis: Mapped[str] = mapped_column(String(16))  # 'source' = stated by the source; 'derived' = computed by us

    recipe: Mapped[Recipe] = relationship(back_populates="diet_tags")
    diet_tag: Mapped[DietTag] = relationship()
