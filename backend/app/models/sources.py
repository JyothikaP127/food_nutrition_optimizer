"""Where data comes from: every food, nutrient value and recipe is traceable to a source release."""

from datetime import date, datetime

from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

# Permission review of a source (C6). Recipes are shown only from 'verified' sources (app/recipes/visibility.py).
PERMISSION_STATUSES = ("unreviewed", "pending", "verified", "rejected")
REVIEW_DECISIONS = ("pending", "verified", "rejected")
PERMISSION_BASES = ("open_licence", "written_permission", "public_domain", "own_content", "unknown")


class DataSource(TimestampMixin, Base):
    """A dataset or publisher, e.g. USDA FDC SR Legacy, the Mendeley recipe dataset, Wikibooks."""

    __tablename__ = "data_source"
    __table_args__ = (
        CheckConstraint("kind IN ('nutrition', 'recipes')", name="kind"),
        CheckConstraint(
            "publication_status IN ('approved', 'pending_review', 'excluded')", name="publication_status"
        ),
        CheckConstraint(
            "permission_status IN ('unreviewed', 'pending', 'verified', 'rejected')", name="permission_status"
        ),
        # A recipe source can only be published once its permission has been verified (defence in depth: the
        # visibility rule checks the same thing).
        CheckConstraint(
            "kind <> 'recipes' OR publication_status <> 'approved' OR permission_status = 'verified'",
            name="published_recipes_need_verified_permission",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(16))
    publisher: Mapped[str | None] = mapped_column(Text)
    homepage_url: Mapped[str | None] = mapped_column(Text)
    license_name: Mapped[str] = mapped_column(Text)
    license_url: Mapped[str | None] = mapped_column(Text)
    attribution_text: Mapped[str] = mapped_column(Text)
    # Whether content from this source may be shown on the public site.
    # Only 'approved' sources are eligible in production; see Settings.allow_unapproved_recipe_sources.
    publication_status: Mapped[str] = mapped_column(String(16), default="pending_review", server_default="pending_review")
    rights_notes: Mapped[str | None] = mapped_column(Text)
    # Outcome of the latest permission review (source_permission_review). Changed only by app/sources.py.
    permission_status: Mapped[str] = mapped_column(String(16), default="unreviewed", server_default="unreviewed")

    releases: Mapped[list["DataSourceRelease"]] = relationship(back_populates="data_source")
    permission_reviews: Mapped[list["SourcePermissionReview"]] = relationship(
        back_populates="data_source", order_by="SourcePermissionReview.id"
    )


class DataSourceRelease(Base):
    """One downloaded file/version of a source, with its checksum."""

    __tablename__ = "data_source_release"
    __table_args__ = (
        UniqueConstraint("data_source_id", "version"),
        CheckConstraint("sha256 IS NULL OR sha256 ~ '^[0-9a-f]{64}$'", name="sha256_hex"),
        CheckConstraint("file_size_bytes IS NULL OR file_size_bytes > 0", name="file_size_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    data_source_id: Mapped[int] = mapped_column(ForeignKey("data_source.id", ondelete="RESTRICT"), index=True)
    version: Mapped[str] = mapped_column(String(64))
    source_url: Mapped[str | None] = mapped_column(Text)
    file_name: Mapped[str | None] = mapped_column(Text)
    file_size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    sha256: Mapped[str | None] = mapped_column(String(64))
    downloaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    imported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    data_source: Mapped[DataSource] = relationship(back_populates="releases")


class SourcePermissionReview(Base):
    """One recorded review of whether (and how) a source's content may be republished. Append-only: a new decision
    is a new row, so the history stays auditable.

    Only a REFERENCE to evidence is stored (e.g. "owner's records: email from X, 2026-10-20, ref AK-1"), never the
    correspondence itself, which stays private and outside the repository and database.
    """

    __tablename__ = "source_permission_review"
    __table_args__ = (
        CheckConstraint("decision IN ('pending', 'verified', 'rejected')", name="decision"),
        CheckConstraint(
            "permission_basis IN ('open_licence', 'written_permission', 'public_domain', 'own_content', 'unknown')",
            name="permission_basis",
        ),
        # A verification must say on what basis, under which licence or permission, on what evidence, by whom and how
        # content must be attributed.
        CheckConstraint(
            "decision <> 'verified' OR (permission_basis <> 'unknown' AND licence_name IS NOT NULL AND "
            "evidence_reference IS NOT NULL AND attribution_requirements IS NOT NULL AND btrim(reviewer) <> '')",
            name="verified_is_complete",
        ),
        CheckConstraint("evidence_reference IS NULL OR length(evidence_reference) <= 500", name="evidence_reference_short"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    data_source_id: Mapped[int] = mapped_column(ForeignKey("data_source.id", ondelete="RESTRICT"), index=True)
    decision: Mapped[str] = mapped_column(String(16))
    permission_basis: Mapped[str] = mapped_column(String(32))
    licence_name: Mapped[str | None] = mapped_column(Text)
    licence_url: Mapped[str | None] = mapped_column(Text)
    evidence_reference: Mapped[str | None] = mapped_column(Text)
    scope: Mapped[str | None] = mapped_column(Text)  # what the permission/licence covers (and doesn't)
    attribution_requirements: Mapped[str | None] = mapped_column(Text)
    restrictions: Mapped[str | None] = mapped_column(Text)
    reviewer: Mapped[str] = mapped_column(Text)
    reviewed_on: Mapped[date] = mapped_column(Date)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    data_source: Mapped[DataSource] = relationship(back_populates="permission_reviews")
