"""Server-side sessions in an httpOnly cookie.

* The cookie holds an opaque 256-bit random token; the database stores only its SHA-256 hash.
* Sessions expire after SESSION_TTL_HOURS and can be revoked (logout, account deletion). A new session is created on
  every login, and any session the browser presented before is revoked (no session fixation).
* CSRF: state-changing requests must send `X-CSRF-Token` = SHA-256("fi-csrf:" + session token). Only the server,
  which can read the httpOnly cookie, can derive it. The frontend receives it from GET /api/auth/me (same-origin,
  `Cache-Control: no-store`, unreadable cross-origin) and keeps it in memory only. In addition, app/security.py
  rejects state-changing requests from untrusted origins, which also covers login and registration.
"""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import Response
from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from app.config import Settings
from app.models.accounts import UserAccount, UserSession

SESSION_COOKIE = "fi_session"
COOKIE_PATH = "/api"  # sent only to the API, never with page or asset requests
CSRF_HEADER = "X-CSRF-Token"
MAX_TOKEN_LENGTH = 128


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def token_hash(token: str) -> str:
    return _sha256(token)


def csrf_token_for(token: str) -> str:
    return _sha256("fi-csrf:" + token)


def csrf_matches(session_token: str, presented: str | None) -> bool:
    return bool(presented) and hmac.compare_digest(csrf_token_for(session_token), presented or "")


def utcnow() -> datetime:
    return datetime.now(UTC)


def create_session(db: Session, user: UserAccount, settings: Settings) -> str:
    """Create a session and return the raw token, which is only ever placed in the cookie."""
    token = secrets.token_urlsafe(32)
    created = utcnow()
    # Housekeeping first: drop this user's expired or revoked sessions.
    db.execute(delete(UserSession).where(
        UserSession.user_id == user.id, or_(UserSession.expires_at <= created, UserSession.revoked_at.is_not(None))
    ))
    db.add(UserSession(user_id=user.id, token_hash=token_hash(token), created_at=created,
                       expires_at=created + timedelta(hours=settings.session_ttl_hours)))
    db.flush()
    return token


def active_session(db: Session, token: str | None) -> UserSession | None:
    if not token or len(token) > MAX_TOKEN_LENGTH:
        return None
    return db.scalars(
        select(UserSession).where(
            UserSession.token_hash == token_hash(token), UserSession.revoked_at.is_(None), UserSession.expires_at > utcnow()
        )
    ).one_or_none()


def revoke_session(db: Session, token: str | None) -> None:
    if token and len(token) <= MAX_TOKEN_LENGTH:
        db.execute(
            update(UserSession)
            .where(UserSession.token_hash == token_hash(token), UserSession.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )


def set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(SESSION_COOKIE, token, max_age=settings.session_ttl_hours * 3600, path=COOKIE_PATH,
                        httponly=True, secure=settings.cookie_secure, samesite="lax")


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(SESSION_COOKIE, path=COOKIE_PATH, httponly=True, secure=settings.cookie_secure, samesite="lax")
