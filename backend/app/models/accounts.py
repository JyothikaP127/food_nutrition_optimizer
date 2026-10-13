"""User accounts, sessions, favorites and meal-plan entries (checkpoint C5, migration 0003).

Deleting a user deletes their sessions, favorites and meal-plan entries (ON DELETE CASCADE). Recipes are never
deleted through these tables: if a recipe is ever deleted, its favorites and planned meals go with it (ON DELETE
CASCADE; SET NULL would leave entries with neither recipe nor note, which the has_content check forbids).
Whether a referenced recipe may be SHOWN is decided at read time by the publication rules
(app/recipes/visibility.py), never by these tables.
"""

from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, SmallInteger, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.recipes import Recipe

MEAL_SLOTS = ("breakfast", "lunch", "dinner", "snacks")
MAX_EMAIL_LENGTH = 254  # RFC 5321 path limit
MAX_NOTE_LENGTH = 80
MAX_PLANNED_SERVINGS = 50


class UserAccount(TimestampMixin, Base):
    __tablename__ = "user_account"
    __table_args__ = (
        # Emails are stored normalised (trimmed, lower-case; app/auth/emails.py), so a plain unique index is enough.
        CheckConstraint(f"email = lower(btrim(email)) AND length(email) BETWEEN 3 AND {MAX_EMAIL_LENGTH}", name="email_normalised"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(MAX_EMAIL_LENGTH), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)  # Argon2id PHC string; never the password
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    sessions: Mapped[list["UserSession"]] = relationship(back_populates="user", cascade="all, delete-orphan", passive_deletes=True)


class UserSession(Base):
    """A login session. Only the SHA-256 hash of the cookie token is stored (a database leak yields no usable session).
    The session's CSRF token is derived from the cookie token (app/auth/sessions.py), so it isn't stored at all."""

    __tablename__ = "user_session"
    __table_args__ = (
        CheckConstraint("expires_at > created_at", name="expires_after_creation"),
        Index("ix_user_session_user_id_active", "user_id", postgresql_where="revoked_at IS NULL"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user_account.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)  # hex SHA-256 of the cookie value
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[UserAccount] = relationship(back_populates="sessions")


class FavoriteRecipe(Base):
    __tablename__ = "favorite_recipe"
    __table_args__ = (UniqueConstraint("user_id", "recipe_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user_account.id", ondelete="CASCADE"))  # covered by the unique index
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipe.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    recipe: Mapped[Recipe] = relationship()


class MealPlanEntry(TimestampMixin, Base):
    """One planned meal: a user's date + slot, with a recipe and/or a short free-text note.

    A user's meal plan is the set of their entries in a date range (the planner shows one week)."""

    __tablename__ = "meal_plan_entry"
    __table_args__ = (
        UniqueConstraint("user_id", "plan_date", "slot"),
        CheckConstraint("slot IN ('breakfast', 'lunch', 'dinner', 'snacks')", name="slot"),
        CheckConstraint("recipe_id IS NOT NULL OR note IS NOT NULL", name="has_content"),
        CheckConstraint(f"note IS NULL OR length(note) BETWEEN 1 AND {MAX_NOTE_LENGTH}", name="note_length"),
        CheckConstraint(f"servings IS NULL OR servings BETWEEN 1 AND {MAX_PLANNED_SERVINGS}", name="servings_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user_account.id", ondelete="CASCADE"))  # leads the unique index
    plan_date: Mapped[date] = mapped_column(Date)
    slot: Mapped[str] = mapped_column(String(16))
    recipe_id: Mapped[int | None] = mapped_column(ForeignKey("recipe.id", ondelete="CASCADE"), index=True)
    note: Mapped[str | None] = mapped_column(String(MAX_NOTE_LENGTH))
    servings: Mapped[int | None] = mapped_column(SmallInteger)

    recipe: Mapped[Recipe | None] = relationship()
