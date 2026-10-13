"""Where data comes from: every food, nutrient value and recipe is traceable to a source release."""

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class DataSource(TimestampMixin, Base):
    """A dataset or publisher, e.g. USDA FDC SR Legacy, the Mendeley recipe dataset, Wikibooks."""

    __tablename__ = "data_source"
    __table_args__ = (
        CheckConstraint("kind IN ('nutrition', 'recipes')", name="kind"),
        CheckConstraint(
            "publication_status IN ('approved', 'pending_review', 'excluded')", name="publication_status"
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

    releases: Mapped[list["DataSourceRelease"]] = relationship(back_populates="data_source")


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
