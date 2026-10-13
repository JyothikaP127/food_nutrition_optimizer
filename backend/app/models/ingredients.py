"""Canonical ingredients, their aliases, and reviewed links to reference foods."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.nutrition import Food


class Ingredient(TimestampMixin, Base):
    __tablename__ = "ingredient"
    __table_args__ = (CheckConstraint("name = lower(btrim(name)) AND name <> ''", name="name_normalised"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text, unique=True)  # normalised, e.g. 'toor dal'

    aliases: Mapped[list["IngredientAlias"]] = relationship(back_populates="ingredient", cascade="all, delete-orphan")
    food_mappings: Mapped[list["IngredientFoodMapping"]] = relationship(
        back_populates="ingredient", cascade="all, delete-orphan"
    )


class IngredientAlias(Base):
    """Another name that means exactly the same ingredient (e.g. 'arhar dal' -> 'toor dal')."""

    __tablename__ = "ingredient_alias"
    __table_args__ = (CheckConstraint("alias = lower(btrim(alias)) AND alias <> ''", name="alias_normalised"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredient.id", ondelete="CASCADE"), index=True)
    alias: Mapped[str] = mapped_column(Text, unique=True)
    note: Mapped[str | None] = mapped_column(Text)

    ingredient: Mapped[Ingredient] = relationship(back_populates="aliases")


class IngredientFoodMapping(TimestampMixin, Base):
    """A documented link from an ingredient to a reference food.

    Only 'verified' mappings may be used for nutrition. 'proposed' ones await review and
    'rejected' ones are kept so the same wrong match isn't proposed again.
    """

    __tablename__ = "ingredient_food_mapping"
    __table_args__ = (
        UniqueConstraint("ingredient_id", "food_id"),
        CheckConstraint("status IN ('proposed', 'verified', 'rejected')", name="status"),
        CheckConstraint("(status = 'verified') = (verified_at IS NOT NULL)", name="verified_has_timestamp"),
        # At most one verified food per ingredient, so nutrition never has to choose between two.
        Index(
            "uq_ingredient_food_mapping_one_verified",
            "ingredient_id",
            unique=True,
            postgresql_where=text("status = 'verified'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredient.id", ondelete="CASCADE"), index=True)
    food_id: Mapped[int] = mapped_column(ForeignKey("food.id", ondelete="RESTRICT"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="proposed", server_default="proposed")
    rationale: Mapped[str] = mapped_column(Text)  # why this food represents the ingredient
    verified_by: Mapped[str | None] = mapped_column(Text)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    ingredient: Mapped[Ingredient] = relationship(back_populates="food_mappings")
    food: Mapped[Food] = relationship()
