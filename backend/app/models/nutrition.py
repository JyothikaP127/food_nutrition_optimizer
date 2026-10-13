"""Nutrients, measurement units and reference foods (USDA FoodData Central)."""

from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.sources import DataSource, DataSourceRelease


class Nutrient(Base):
    """A nutrient as defined by the source (one row per FDC nutrient id; methods are never merged)."""

    __tablename__ = "nutrient"
    __table_args__ = (CheckConstraint("unit IN ('g', 'mg', 'ug', 'kcal', 'kJ')", name="unit"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(Text)
    unit: Mapped[str] = mapped_column(String(8))
    fdc_nutrient_id: Mapped[int | None] = mapped_column(Integer, unique=True)
    description: Mapped[str | None] = mapped_column(Text)


class Unit(Base):
    """Measurement unit. Only mass units have an exact gram factor; volume needs a food-specific weight."""

    __tablename__ = "unit"
    __table_args__ = (
        CheckConstraint("kind IN ('mass', 'volume', 'count', 'other')", name="kind"),
        CheckConstraint("(kind = 'mass') = (grams_per_unit IS NOT NULL)", name="mass_has_grams"),
        CheckConstraint("(kind = 'volume') = (milliliters_per_unit IS NOT NULL)", name="volume_has_ml"),
        CheckConstraint("grams_per_unit IS NULL OR grams_per_unit > 0", name="grams_positive"),
        CheckConstraint("milliliters_per_unit IS NULL OR milliliters_per_unit > 0", name="ml_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(8))
    # NUMERIC(24,15) holds the exact US customary definitions (e.g. tbsp = 14.78676478125 ml).
    grams_per_unit: Mapped[Decimal | None] = mapped_column(Numeric(24, 15))
    milliliters_per_unit: Mapped[Decimal | None] = mapped_column(Numeric(24, 15))
    definition_note: Mapped[str | None] = mapped_column(Text)


class Food(TimestampMixin, Base):
    """A reference food from a nutrition source (e.g. FDC 'Lentils, pink or red, raw')."""

    __tablename__ = "food"
    __table_args__ = (UniqueConstraint("data_source_id", "source_food_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    data_source_id: Mapped[int] = mapped_column(ForeignKey("data_source.id", ondelete="RESTRICT"))
    release_id: Mapped[int] = mapped_column(ForeignKey("data_source_release.id", ondelete="RESTRICT"), index=True)
    source_food_id: Mapped[str] = mapped_column(String(64))  # FDC fdc_id
    data_type: Mapped[str] = mapped_column(String(64))  # e.g. foundation_food, sr_legacy_food
    description: Mapped[str] = mapped_column(Text)
    food_category: Mapped[str | None] = mapped_column(Text)
    publication_date: Mapped[date | None] = mapped_column(Date)

    data_source: Mapped[DataSource] = relationship()
    release: Mapped[DataSourceRelease] = relationship()
    nutrients: Mapped[list["FoodNutrient"]] = relationship(back_populates="food", cascade="all, delete-orphan")
    portions: Mapped[list["FoodPortion"]] = relationship(back_populates="food", cascade="all, delete-orphan")


class FoodNutrient(Base):
    """Amount of a nutrient per 100 g of the food, exactly as published. Missing values have no row.

    Values are not clamped: FDC publishes small negative "Carbohydrate, by difference" values
    (calculated as 100 - water - protein - fat - ash) for 10 Foundation Foods (raw chicken with skin,
    -0.17 to -0.48 g in the 2026-04 release). How to treat them in recipe totals is decided in Phase 4.
    """

    __tablename__ = "food_nutrient"

    food_id: Mapped[int] = mapped_column(ForeignKey("food.id", ondelete="CASCADE"), primary_key=True)
    nutrient_id: Mapped[int] = mapped_column(ForeignKey("nutrient.id", ondelete="RESTRICT"), primary_key=True, index=True)
    # Unscaled NUMERIC keeps every published digit (Foundation Foods uses up to 8 decimal places).
    amount_per_100g: Mapped[Decimal] = mapped_column(Numeric())
    source_row_id: Mapped[str | None] = mapped_column(String(64))  # FDC food_nutrient.id
    source_derivation_id: Mapped[int | None] = mapped_column(Integer)  # FDC derivation_id, when given

    food: Mapped[Food] = relationship(back_populates="nutrients")
    nutrient: Mapped[Nutrient] = relationship()


class FoodPortion(Base):
    """A household measure for a specific food and its published gram weight (e.g. 1 cup chopped = 91 g)."""

    __tablename__ = "food_portion"
    __table_args__ = (
        UniqueConstraint("food_id", "source_portion_id"),
        CheckConstraint("gram_weight > 0", name="gram_weight_positive"),
        CheckConstraint("amount IS NULL OR amount > 0", name="amount_positive"),
        CheckConstraint(
            "unit_match_method IS NULL OR unit_match_method IN ('source_measure_unit', 'modifier_prefix')",
            name="unit_match_method",
        ),
        CheckConstraint("(unit_id IS NULL) = (unit_match_method IS NULL)", name="unit_has_method"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    food_id: Mapped[int] = mapped_column(ForeignKey("food.id", ondelete="CASCADE"), index=True)
    source_portion_id: Mapped[str] = mapped_column(String(64))
    seq_num: Mapped[int | None] = mapped_column(Integer)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    source_unit_name: Mapped[str | None] = mapped_column(Text)  # FDC measure_unit name, e.g. 'cup', 'undetermined'
    modifier: Mapped[str | None] = mapped_column(Text)
    portion_description: Mapped[str | None] = mapped_column(Text)
    gram_weight: Mapped[Decimal] = mapped_column(Numeric(12, 4))
    # Our normalised unit, set only when it can be identified unambiguously (see importer rules).
    unit_id: Mapped[int | None] = mapped_column(ForeignKey("unit.id", ondelete="RESTRICT"))
    unit_match_method: Mapped[str | None] = mapped_column(String(32))

    food: Mapped[Food] = relationship(back_populates="portions")
    unit: Mapped[Unit | None] = relationship()
