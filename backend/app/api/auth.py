"""Registration, login, logout, current user and account deletion.

Responses never reveal whether an email is registered:
  * registration answers 202 with the same message for new and existing emails (an existing account is not touched,
    and the same password-hashing work is done either way); the user then signs in;
  * login failures always say "Email or password is incorrect." after the same hashing work.
Attempts are limited per client (app/security.py, group "auth") and per email address (below).
Passwords, cookies and tokens are never logged or returned (the CSRF token is derived; see app/auth/sessions.py).
"""

import hashlib
import logging
import secrets
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.deps import CsrfUser, CurrentUser
from app.auth.emails import InvalidEmailError, normalise_email
from app.auth.passwords import MAX_PASSWORD_LENGTH, WeakPasswordError, check_password_rules, hash_password, needs_rehash, verify_password
from app.auth.sessions import (
    SESSION_COOKIE,
    clear_session_cookie,
    create_session,
    csrf_token_for,
    revoke_session,
    set_session_cookie,
    utcnow,
)
from app.config import Settings, get_settings
from app.db import get_session
from app.models.accounts import MAX_EMAIL_LENGTH, UserAccount, UserSession
from app.security import Rate, TokenBucketLimiter

router = APIRouter(prefix="/auth", tags=["accounts"])
log = logging.getLogger("app.auth")

DbDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]

LOGIN_FAILED = "Email or password is incorrect."
REGISTERED = "If this email address can be used, your account is ready. Please sign in."
TOO_MANY = "Too many attempts. Please wait a few minutes and try again."
# Per-email limit (in addition to the per-client limit): slows password guessing against one account from many
# addresses. In-process, like all limits here (docs/DEPLOYMENT.md §9). Trade-off: it lets someone delay a victim's
# logins for up to 15 minutes; it never locks the account.
_per_email = TokenBucketLimiter(Rate(10, 15 * 60))
_email_salt = secrets.token_bytes(16)


def _email_key(email: str) -> str:
    return hashlib.sha256(_email_salt + email.encode()).hexdigest()


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=MAX_EMAIL_LENGTH)
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)


class AccountDeletion(BaseModel):
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)


class Message(BaseModel):
    detail: str


class Me(BaseModel):
    email: str
    csrf_token: str = Field(description="Send as X-CSRF-Token on state-changing requests; keep in memory only")


def _email_or_422(raw: str) -> str:
    try:
        return normalise_email(raw)
    except InvalidEmailError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.post("/register", status_code=202, response_model=Message)
def register(body: Credentials, db: DbDep) -> Message:
    email = _email_or_422(body.email)
    try:
        check_password_rules(body.password, email)
    except WeakPasswordError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    if _per_email.hit(_email_key(email)) > 0:
        raise HTTPException(status_code=429, detail=TOO_MANY)
    password_hash = hash_password(body.password)  # same work whether or not the email is taken
    if db.scalar(select(UserAccount.id).where(UserAccount.email == email)) is None:
        db.add(UserAccount(email=email, password_hash=password_hash))
        try:
            db.commit()
        except IntegrityError:  # registered concurrently: same answer
            db.rollback()
    return Message(detail=REGISTERED)


@router.post("/login", response_model=Me)
def login(body: Credentials, response: Response, db: DbDep, settings: SettingsDep,
          previous: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None) -> Me:
    try:
        email = normalise_email(body.email)
    except InvalidEmailError:
        email = None
    if email is not None and _per_email.hit(_email_key(email)) > 0:
        raise HTTPException(status_code=429, detail=TOO_MANY)
    user = db.scalars(select(UserAccount).where(UserAccount.email == email)).one_or_none() if email else None
    if not verify_password(user.password_hash if user else None, body.password) or user is None:
        log.info("login_failed")  # no email, no password, no address
        raise HTTPException(status_code=401, detail=LOGIN_FAILED)
    revoke_session(db, previous)  # never keep (or adopt) a session presented before authentication
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    user.last_login_at = utcnow()
    token = create_session(db, user, settings)
    db.commit()
    set_session_cookie(response, token, settings)
    log.info("login_succeeded", extra={"fields": {"user_id": user.id}})
    return Me(email=user.email, csrf_token=csrf_token_for(token))


@router.get("/me", response_model=Me)
def me(signed_in: CurrentUser) -> Me:
    return Me(email=signed_in.user.email, csrf_token=csrf_token_for(signed_in.token))


@router.post("/logout", status_code=204)
def logout(signed_in: CsrfUser, response: Response, db: DbDep, settings: SettingsDep) -> Response:
    revoke_session(db, signed_in.token)
    db.commit()
    clear_session_cookie(response, settings)
    response.status_code = 204
    return response


@router.post("/logout-everywhere", status_code=204)
def logout_everywhere(signed_in: CsrfUser, response: Response, db: DbDep, settings: SettingsDep) -> Response:
    db.execute(delete(UserSession).where(UserSession.user_id == signed_in.user.id))
    db.commit()
    clear_session_cookie(response, settings)
    response.status_code = 204
    return response


@router.post("/delete-account", status_code=204)
def delete_account(body: AccountDeletion, signed_in: CsrfUser, response: Response, db: DbDep, settings: SettingsDep) -> Response:
    """Permanently deletes the account; its sessions, favorites and meal-plan entries go with it (ON DELETE CASCADE)."""
    user = signed_in.user
    if not verify_password(user.password_hash, body.password):
        raise HTTPException(status_code=403, detail="The password is incorrect.")
    db.delete(user)
    db.commit()
    clear_session_cookie(response, settings)
    log.info("account_deleted")
    response.status_code = 204
    return response
