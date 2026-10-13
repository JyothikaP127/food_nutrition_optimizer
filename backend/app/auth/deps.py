"""FastAPI dependencies for signed-in endpoints. The user always comes from the validated session cookie, never from
anything else the client sends."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Cookie, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.auth.sessions import CSRF_HEADER, SESSION_COOKIE, active_session, csrf_matches
from app.db import get_session
from app.models.accounts import UserAccount

NOT_SIGNED_IN = "Please sign in to continue."
CSRF_FAILED = "This request couldn't be verified. Reload the page and try again."


@dataclass
class SignedIn:
    user: UserAccount
    token: str


def current_session(
    db: Annotated[Session, Depends(get_session)],
    session_cookie: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> SignedIn:
    found = active_session(db, session_cookie)
    if found is None or session_cookie is None:  # missing, unknown, expired and revoked all look the same
        raise HTTPException(status_code=401, detail=NOT_SIGNED_IN)
    return SignedIn(user=found.user, token=session_cookie)


def csrf_protected(
    signed_in: Annotated[SignedIn, Depends(current_session)],
    csrf_token: Annotated[str | None, Header(alias=CSRF_HEADER)] = None,
) -> SignedIn:
    if not csrf_matches(signed_in.token, csrf_token):
        raise HTTPException(status_code=403, detail=CSRF_FAILED)
    return signed_in


CurrentUser = Annotated[SignedIn, Depends(current_session)]
CsrfUser = Annotated[SignedIn, Depends(csrf_protected)]
