"""source permission reviews

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-14

Adds an auditable permission review for data sources (checkpoint C6):
  * data_source.permission_status  'unreviewed' (default) | 'pending' | 'verified' | 'rejected'
  * source_permission_review        append-only review records (decision, basis, licence, evidence REFERENCE,
                                    scope, attribution requirements, restrictions, reviewer, date)
  * CHECK: a recipe source can only have publication_status 'approved' if its permission_status is 'verified'.

Fail-closed data step: a recipe source that is 'approved' but has no verified review (there should be none: no recipe
source has been approved so far) is set back to 'pending_review' before the new constraint is added. Nothing is
deleted; USDA (nutrition) sources are not affected; recipes, ingredients and nutrition data are untouched.

Downgrade drops the review table and the new column/constraints, so recorded reviews are lost. Publication statuses
changed by the fail-closed step are NOT restored.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "data_source",
        sa.Column("permission_status", sa.String(length=16), server_default="unreviewed", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_data_source_permission_status"), "data_source",
        "permission_status IN ('unreviewed', 'pending', 'verified', 'rejected')",
    )
    # Fail closed (see docstring).
    op.execute(
        "UPDATE data_source SET publication_status = 'pending_review' "
        "WHERE kind = 'recipes' AND publication_status = 'approved' AND permission_status <> 'verified'"
    )
    op.create_check_constraint(
        op.f("ck_data_source_published_recipes_need_verified_permission"), "data_source",
        "kind <> 'recipes' OR publication_status <> 'approved' OR permission_status = 'verified'",
    )
    op.create_table(
        "source_permission_review",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("data_source_id", sa.Integer(), nullable=False),
        sa.Column("decision", sa.String(length=16), nullable=False),
        sa.Column("permission_basis", sa.String(length=32), nullable=False),
        sa.Column("licence_name", sa.Text(), nullable=True),
        sa.Column("licence_url", sa.Text(), nullable=True),
        sa.Column("evidence_reference", sa.Text(), nullable=True),
        sa.Column("scope", sa.Text(), nullable=True),
        sa.Column("attribution_requirements", sa.Text(), nullable=True),
        sa.Column("restrictions", sa.Text(), nullable=True),
        sa.Column("reviewer", sa.Text(), nullable=False),
        sa.Column("reviewed_on", sa.Date(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("decision IN ('pending', 'verified', 'rejected')", name=op.f("ck_source_permission_review_decision")),
        sa.CheckConstraint(
            "permission_basis IN ('open_licence', 'written_permission', 'public_domain', 'own_content', 'unknown')",
            name=op.f("ck_source_permission_review_permission_basis"),
        ),
        sa.CheckConstraint(
            "decision <> 'verified' OR (permission_basis <> 'unknown' AND licence_name IS NOT NULL AND "
            "evidence_reference IS NOT NULL AND attribution_requirements IS NOT NULL AND btrim(reviewer) <> '')",
            name=op.f("ck_source_permission_review_verified_is_complete"),
        ),
        sa.CheckConstraint(
            "evidence_reference IS NULL OR length(evidence_reference) <= 500",
            name=op.f("ck_source_permission_review_evidence_reference_short"),
        ),
        sa.ForeignKeyConstraint(
            ["data_source_id"], ["data_source.id"],
            name=op.f("fk_source_permission_review_data_source_id_data_source"), ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_source_permission_review")),
    )
    op.create_index(
        op.f("ix_source_permission_review_data_source_id"), "source_permission_review", ["data_source_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_source_permission_review_data_source_id"), table_name="source_permission_review")
    op.drop_table("source_permission_review")
    op.drop_constraint(op.f("ck_data_source_published_recipes_need_verified_permission"), "data_source", type_="check")
    op.drop_constraint(op.f("ck_data_source_permission_status"), "data_source", type_="check")
    op.drop_column("data_source", "permission_status")
