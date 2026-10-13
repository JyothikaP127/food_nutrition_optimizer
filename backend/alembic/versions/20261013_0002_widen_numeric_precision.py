"""widen numeric precision for nutrient amounts and unit factors

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-13

Only column TYPES change, and only to wider types, so no existing value can be lost:
  * food_nutrient.amount_per_100g   NUMERIC(14,4)  -> NUMERIC (unscaled, keeps every published digit)
  * unit.grams_per_unit             NUMERIC(14,9)  -> NUMERIC(24,15)
  * unit.milliliters_per_unit       NUMERIC(14,9)  -> NUMERIC(24,15)
No table, column, row or constraint is dropped or truncated. PostgreSQL rewrites the two tables while
converting (food_nutrient has ~55k rows locally), holding a lock for a few seconds.

Values that were already rounded by 0001 are NOT restored by this migration. Re-run the USDA importer
(python -m app.importers.fdc) afterwards: it updates the existing rows in place with the full published values.

Downgrade narrows the columns again and therefore rounds values back to 4 / 9 decimal places.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: Union[str, Sequence[str], None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "food_nutrient", "amount_per_100g",
        existing_type=sa.Numeric(14, 4), type_=sa.Numeric(), existing_nullable=False,
    )
    for column in ("grams_per_unit", "milliliters_per_unit"):
        op.alter_column(
            "unit", column,
            existing_type=sa.Numeric(14, 9), type_=sa.Numeric(24, 15), existing_nullable=True,
        )


def downgrade() -> None:
    # Lossy: values are rounded to the narrower scales.
    for column in ("grams_per_unit", "milliliters_per_unit"):
        op.alter_column(
            "unit", column,
            existing_type=sa.Numeric(24, 15), type_=sa.Numeric(14, 9), existing_nullable=True,
        )
    op.alter_column(
        "food_nutrient", "amount_per_100g",
        existing_type=sa.Numeric(), type_=sa.Numeric(14, 4), existing_nullable=False,
    )
