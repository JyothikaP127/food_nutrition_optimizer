"""Source permission reviews and publication (checkpoint C6).

A recipe becomes public only after THREE explicit, separate steps, each recorded:
  1. review   a permission review with decision 'verified' (basis, licence or permission, evidence REFERENCE,
              scope, attribution requirements, reviewer, date). Appended to source_permission_review.
  2. publish  the source's publication_status -> 'approved' (refused unless step 1 is verified).
  3. approve-recipes  the source's 'pending_review' recipes -> 'approved' (refused unless step 1 is verified).
Any later review that is not 'verified' (pending or rejected) immediately unpublishes the source (fail closed).
Visibility then follows app/recipes/visibility.py: recipe approved + source approved + permission verified.

Never record the evidence itself (emails, letters, contracts): only a reference to where the owner keeps it.

Usage (from backend/; uses MIGRATION_DATABASE_URL or DATABASE_URL). Writes are dry runs unless --yes is given:
    python -m app.sources show
    python -m app.sources review --source wikibooks_cookbook --decision pending --basis open_licence \\
        --licence-name "CC BY-SA 4.0" --reviewer "Project owner" --reviewed-on 2026-10-14 [--evidence ...] [--yes]
    python -m app.sources publish --source CODE [--yes]
    python -m app.sources approve-recipes --source CODE [--yes]
    python -m app.sources unpublish --source CODE [--yes]
"""

import argparse
import sys
from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select, update
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import create_db_engine
from app.models import DataSource, Recipe, SourcePermissionReview
from app.models.sources import PERMISSION_BASES, REVIEW_DECISIONS

MAX_EVIDENCE_REFERENCE = 500


class SourceReviewError(ValueError):
    pass


@dataclass(frozen=True)
class ReviewInput:
    decision: str
    basis: str
    reviewer: str
    reviewed_on: date
    licence_name: str | None = None
    licence_url: str | None = None
    evidence_reference: str | None = None
    scope: str | None = None
    attribution_requirements: str | None = None
    restrictions: str | None = None


def _blank(text: str | None) -> bool:
    return text is None or not text.strip()


def validate_review(review: ReviewInput, today: date | None = None) -> None:
    today = today or date.today()
    if review.decision not in REVIEW_DECISIONS:
        raise SourceReviewError(f"decision must be one of {', '.join(REVIEW_DECISIONS)}")
    if review.basis not in PERMISSION_BASES:
        raise SourceReviewError(f"basis must be one of {', '.join(PERMISSION_BASES)}")
    if _blank(review.reviewer):
        raise SourceReviewError("reviewer is required (who made this decision)")
    if review.reviewed_on > today:
        raise SourceReviewError("reviewed_on can't be in the future")
    if review.evidence_reference and len(review.evidence_reference) > MAX_EVIDENCE_REFERENCE:
        raise SourceReviewError(
            f"evidence_reference is limited to {MAX_EVIDENCE_REFERENCE} characters: record WHERE the evidence is kept, "
            "not the evidence itself"
        )
    if review.decision == "verified":
        missing = [name for name, value in (
            ("licence_name", review.licence_name), ("evidence_reference", review.evidence_reference),
            ("attribution_requirements", review.attribution_requirements),
        ) if _blank(value)]
        if review.basis == "unknown":
            missing.append("basis (not 'unknown')")
        if review.basis == "written_permission" and _blank(review.scope):
            missing.append("scope (what the written permission covers)")
        if missing:
            raise SourceReviewError("a verified review needs: " + ", ".join(missing))


def _source(session: Session, code: str) -> DataSource:
    source = session.scalars(select(DataSource).where(DataSource.code == code)).one_or_none()
    if source is None:
        raise SourceReviewError(f"unknown source {code!r} (see `python -m app.sources show`)")
    return source


def record_review(session: Session, code: str, review: ReviewInput, today: date | None = None) -> list[str]:
    """Append a review and set the source's permission_status. Returns human-readable notes."""
    validate_review(review, today)
    source = _source(session, code)
    session.add(SourcePermissionReview(
        data_source_id=source.id, decision=review.decision, permission_basis=review.basis,
        licence_name=review.licence_name, licence_url=review.licence_url, evidence_reference=review.evidence_reference,
        scope=review.scope, attribution_requirements=review.attribution_requirements, restrictions=review.restrictions,
        reviewer=review.reviewer.strip(), reviewed_on=review.reviewed_on,
    ))
    notes = [f"{code}: permission {source.permission_status} -> {review.decision}"]
    if review.decision != "verified" and source.publication_status == "approved":
        source.publication_status = "pending_review"  # fail closed: must be set before the permission changes
        notes.append(f"{code}: unpublished (publication_status -> pending_review) because permission is not verified")
        session.flush()
    source.permission_status = review.decision
    session.flush()
    return notes


def latest_review(session: Session, source: DataSource) -> SourcePermissionReview | None:
    return session.scalars(
        select(SourcePermissionReview).where(SourcePermissionReview.data_source_id == source.id)
        .order_by(SourcePermissionReview.id.desc()).limit(1)
    ).one_or_none()


def _require_verified(session: Session, source: DataSource) -> None:
    review = latest_review(session, source)
    if source.permission_status != "verified" or review is None or review.decision != "verified":
        raise SourceReviewError(f"{source.code}: permission is {source.permission_status!r}; record a verified review first")
    if _blank(review.attribution_requirements):
        raise SourceReviewError(f"{source.code}: the verified review has no attribution requirements")


def publish_source(session: Session, code: str) -> list[str]:
    source = _source(session, code)
    if source.kind != "recipes":
        raise SourceReviewError(f"{code}: only recipe sources are published with this tool")
    _require_verified(session, source)
    previous, source.publication_status = source.publication_status, "approved"
    session.flush()
    return [f"{code}: publication_status {previous} -> approved"]


def unpublish_source(session: Session, code: str) -> list[str]:
    source = _source(session, code)
    previous, source.publication_status = source.publication_status, "pending_review"
    session.flush()
    return [f"{code}: publication_status {previous} -> pending_review"]


def approve_recipes(session: Session, code: str) -> list[str]:
    source = _source(session, code)
    _require_verified(session, source)
    changed = session.execute(
        update(Recipe).where(Recipe.data_source_id == source.id, Recipe.publication_status == "pending_review")
        .values(publication_status="approved")
    ).rowcount
    session.flush()
    return [f"{code}: {changed} pending recipes -> approved ('excluded' recipes are left alone)"]


def describe(session: Session) -> list[str]:
    lines = []
    for source in session.scalars(select(DataSource).order_by(DataSource.kind, DataSource.code)):
        counts = dict(session.execute(
            select(Recipe.publication_status, func.count()).where(Recipe.data_source_id == source.id)
            .group_by(Recipe.publication_status)
        ).all())
        review = latest_review(session, source)
        last = f"{review.decision} on {review.reviewed_on} by {review.reviewer} ({review.permission_basis})" if review else "none"
        lines.append(f"{source.code} [{source.kind}] publication={source.publication_status} permission={source.permission_status} "
                     f"recipes={counts or '-'} latest review: {last}")
    return lines


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Record source permission reviews and publish sources (C6).")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("show")
    review = sub.add_parser("review")
    review.add_argument("--source", required=True)
    review.add_argument("--decision", required=True, choices=REVIEW_DECISIONS)
    review.add_argument("--basis", required=True, choices=PERMISSION_BASES)
    review.add_argument("--reviewer", required=True)
    review.add_argument("--reviewed-on", required=True, type=date.fromisoformat)
    for name in ("licence-name", "licence-url", "evidence", "scope", "attribution", "restrictions"):
        review.add_argument(f"--{name}")
    for name in ("publish", "approve-recipes", "unpublish"):
        sub.add_parser(name).add_argument("--source", required=True)
    for command in sub.choices.values():
        command.add_argument("--yes", action="store_true", help="write the change (default: dry run, rolled back)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    url = get_settings().effective_migration_url
    if not url:
        print("Set MIGRATION_DATABASE_URL or DATABASE_URL first.", file=sys.stderr)
        return 2
    host = make_url(url).host or ""
    print(f"Database: {'LOCAL' if host in ('localhost', '127.0.0.1') else 'REMOTE'} ({make_url(url).database})")
    engine = create_db_engine(url)
    try:
        with Session(engine) as session:
            try:
                if args.command == "show":
                    notes = describe(session)
                elif args.command == "review":
                    notes = record_review(session, args.source, ReviewInput(
                        decision=args.decision, basis=args.basis, reviewer=args.reviewer, reviewed_on=args.reviewed_on,
                        licence_name=args.licence_name, licence_url=args.licence_url, evidence_reference=args.evidence,
                        scope=args.scope, attribution_requirements=args.attribution, restrictions=args.restrictions,
                    ))
                else:
                    action = {"publish": publish_source, "approve-recipes": approve_recipes, "unpublish": unpublish_source}
                    notes = action[args.command](session, args.source)
            except SourceReviewError as exc:
                session.rollback()
                print(f"Refused: {exc}", file=sys.stderr)
                return 4
            print("\n".join(notes))
            if args.command != "show" and args.yes:
                session.commit()
                print("Saved.")
            else:
                session.rollback()
                if args.command != "show":
                    print("Dry run: nothing saved (add --yes to save).")
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
