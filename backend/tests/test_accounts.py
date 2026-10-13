"""C5: accounts, sessions, CSRF, favorites and meal plans (test database only; every test is rolled back).

Two users ("alice", "bob") are used throughout to prove that one user can never read or change the other's data.
Recipes are TEST FIXTURES: one approved (visible) and one pending_review (hidden, like the Mendeley data).
"""

import uuid
from collections.abc import Iterator
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api import auth as auth_api
from app.auth.sessions import SESSION_COOKIE, token_hash, utcnow
from app.config import Settings, get_settings
from app.db import get_session
from app.main import create_app
from app.models import DataSource, Recipe
from app.models.accounts import FavoriteRecipe, MealPlanEntry, UserAccount, UserSession
from app.security import Rate, TokenBucketLimiter

PASSWORD = "correct horse battery"
ORIGIN = {"Origin": "http://testserver"}


def make_settings(**kwargs: object) -> Settings:
    kwargs.setdefault("environment", "test")
    kwargs.setdefault("rate_limit_enabled", False)
    return Settings(_env_file=None, **kwargs)  # type: ignore[call-arg]


@pytest.fixture(autouse=True)
def fresh_email_limiter(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth_api, "_per_email", TokenBucketLimiter(Rate(1000, 60)))


@pytest.fixture
def recipes(db_session: Session) -> dict[str, Recipe]:
    approved = DataSource(code="fx_ok", name="Fixture approved", kind="recipes", license_name="fixture",
                          attribution_text="fixture", publication_status="approved", permission_status="verified")
    pending = DataSource(code="fx_pending", name="Fixture pending", kind="recipes", license_name="fixture",
                         attribution_text="fixture", publication_status="pending_review")
    made = {
        "visible": Recipe(data_source=approved, source_recipe_id="1", slug="fixture-visible", title="Fixture visible",
                          servings=4, publication_status="approved"),
        "hidden": Recipe(data_source=pending, source_recipe_id="2", slug="fixture-hidden", title="Fixture hidden secret",
                         servings=2, publication_status="pending_review"),
    }
    db_session.add_all(made.values())
    db_session.flush()
    return made


def make_client(db_session: Session, settings: Settings | None = None) -> TestClient:
    settings = settings or make_settings()
    app = create_app(settings)
    app.dependency_overrides[get_session] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app, headers=ORIGIN)


def email() -> str:
    return f"user-{uuid.uuid4().hex[:8]}@example.org"


def signed_in(db_session: Session, address: str | None = None, settings: Settings | None = None) -> tuple[TestClient, str, str]:
    """A client logged in as a fresh user. Returns (client, email, csrf token)."""
    client = make_client(db_session, settings)
    address = address or email()
    assert client.post("/api/auth/register", json={"email": address, "password": PASSWORD}).status_code == 202
    r = client.post("/api/auth/login", json={"email": address, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return client, address, r.json()["csrf_token"]


@pytest.fixture
def alice(db_session: Session) -> Iterator[tuple[TestClient, str, str]]:
    yield signed_in(db_session)


@pytest.fixture
def bob(db_session: Session) -> Iterator[tuple[TestClient, str, str]]:
    yield signed_in(db_session)


# --- Registration and passwords -----------------------------------------------------------------------------------

def test_registration_stores_only_an_argon2id_hash_and_normalised_email(db_session: Session) -> None:
    client = make_client(db_session)
    r = client.post("/api/auth/register", json={"email": "  Mixed.Case@Example.ORG ", "password": PASSWORD})
    assert r.status_code == 202 and "Please sign in" in r.json()["detail"]
    user = db_session.scalars(select(UserAccount).where(UserAccount.email == "mixed.case@example.org")).one()
    assert user.password_hash.startswith("$argon2id$") and PASSWORD not in user.password_hash
    assert "set-cookie" not in r.headers  # registering never signs anyone in


def test_registration_does_not_reveal_existing_accounts(db_session: Session) -> None:
    client = make_client(db_session)
    address = email()
    first = client.post("/api/auth/register", json={"email": address, "password": PASSWORD})
    original = db_session.scalars(select(UserAccount.password_hash).where(UserAccount.email == address)).one()
    again = client.post("/api/auth/register", json={"email": address.upper(), "password": "another password 99"})
    assert (first.status_code, first.json()) == (again.status_code, again.json())
    assert db_session.scalars(select(UserAccount.password_hash).where(UserAccount.email == address)).one() == original
    assert db_session.scalar(select(func.count()).select_from(UserAccount).where(UserAccount.email == address)) == 1


@pytest.mark.parametrize(
    ("address", "password"),
    [("not-an-email", PASSWORD), ("a@b", PASSWORD), ("x@example.org", "short"), ("x@example.org", "aaaaaaaaaaaa"),
     ("pw@example.org", "pw@example.org"), ("x@example.org", "y" * 129)],
)
def test_registration_validation(db_session: Session, address: str, password: str) -> None:
    r = make_client(db_session).post("/api/auth/register", json={"email": address, "password": password})
    assert r.status_code == 422 and password not in r.text


# --- Login, sessions, cookies -------------------------------------------------------------------------------------

def test_login_sets_a_hardened_session_cookie_and_me_works(db_session: Session) -> None:
    client, address, csrf = signed_in(db_session)
    cookie = next(c for c in client.cookies.jar if c.name == SESSION_COOKIE)
    assert cookie.path == "/api" and cookie.has_nonstandard_attr("HttpOnly")
    assert cookie.get_nonstandard_attr("SameSite", "").lower() == "lax" and not cookie.secure  # local http
    me = client.get("/api/auth/me").json()
    assert me == {"email": address, "csrf_token": csrf}
    stored = db_session.scalars(select(UserSession.token_hash)).all()
    assert token_hash(cookie.value) in stored and cookie.value not in stored  # only the hash is stored


def test_session_cookie_is_secure_when_deployed(db_session: Session, recipes: dict[str, Recipe]) -> None:
    settings = make_settings(environment="production", cors_origins="", csrf_trusted_origins="https://fi.example",
                             database_url="postgresql+psycopg://u:p@db.example/x?sslmode=require")
    client = make_client(db_session, settings)
    address = email()
    client.post("/api/auth/register", json={"email": address, "password": PASSWORD})
    r = client.post("/api/auth/login", json={"email": address, "password": PASSWORD})
    set_cookie = r.headers["set-cookie"]
    for part in ("HttpOnly", "Secure", "Path=/api", "SameSite=lax"):
        assert part.lower() in set_cookie.lower()


def test_failed_logins_are_generic(db_session: Session) -> None:
    client, address, _ = signed_in(db_session)
    wrong = make_client(db_session).post("/api/auth/login", json={"email": address, "password": "wrong password!!"})
    unknown = make_client(db_session).post("/api/auth/login", json={"email": email(), "password": PASSWORD})
    malformed = make_client(db_session).post("/api/auth/login", json={"email": "nonsense", "password": PASSWORD})
    assert wrong.status_code == unknown.status_code == malformed.status_code == 401
    assert wrong.json() == unknown.json() == malformed.json() == {"detail": "Email or password is incorrect."}
    assert "set-cookie" not in wrong.headers


def test_unauthenticated_requests_are_refused(db_session: Session, recipes: dict[str, Recipe]) -> None:
    client = make_client(db_session)
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/me/favorites").status_code == 401
    assert client.get("/api/me/meal-plan", params={"start": "2026-10-12", "end": "2026-10-18"}).status_code == 401
    assert client.put("/api/me/favorites/fixture-visible").status_code == 401
    client.cookies.set(SESSION_COOKIE, "forged-token", path="/api")
    assert client.get("/api/auth/me").status_code == 401


def test_expired_and_revoked_sessions_do_not_authorise(db_session: Session) -> None:
    client, _, csrf = signed_in(db_session)
    db_session.execute(update(UserSession).values(expires_at=utcnow() - timedelta(seconds=1), created_at=utcnow() - timedelta(days=1)))
    assert client.get("/api/auth/me").status_code == 401
    client2, _, csrf2 = signed_in(db_session)
    db_session.execute(update(UserSession).values(revoked_at=utcnow()))
    assert client2.get("/api/auth/me").status_code == 401


def test_login_replaces_any_previous_session(db_session: Session) -> None:
    client, address, _ = signed_in(db_session)
    old = client.cookies.get(SESSION_COOKIE)
    r = client.post("/api/auth/login", json={"email": address, "password": PASSWORD})
    new = client.cookies.get(SESSION_COOKIE)
    assert r.status_code == 200 and new != old
    # the pre-login session is revoked (and then purged): it can't be reused, so no session fixation
    assert db_session.scalars(select(UserSession).where(UserSession.token_hash == token_hash(old),
                                                        UserSession.revoked_at.is_(None))).one_or_none() is None
    replay = make_client(db_session)
    replay.cookies.set(SESSION_COOKIE, old, path="/api")
    assert replay.get("/api/auth/me").status_code == 401


def test_logout_requires_csrf_and_revokes_server_side(db_session: Session) -> None:
    client, _, csrf = signed_in(db_session)
    token = client.cookies.get(SESSION_COOKIE)
    assert client.post("/api/auth/logout").status_code == 403
    assert client.post("/api/auth/logout", headers={"X-CSRF-Token": "0" * 64}).status_code == 403
    r = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
    assert r.status_code == 204 and "max-age=0" in r.headers["set-cookie"].lower()
    # even a client that kept the old cookie is now refused
    replay = make_client(db_session)
    replay.cookies.set(SESSION_COOKIE, token, path="/api")
    assert replay.get("/api/auth/me").status_code == 401


def test_logout_everywhere_ends_every_session(db_session: Session) -> None:
    address = email()
    first, _, csrf = signed_in(db_session, address)
    second = make_client(db_session)
    second.post("/api/auth/login", json={"email": address, "password": PASSWORD})
    assert second.get("/api/auth/me").status_code == 200
    assert first.post("/api/auth/logout-everywhere", headers={"X-CSRF-Token": csrf}).status_code == 204
    assert second.get("/api/auth/me").status_code == 401


def test_csrf_token_of_one_user_does_not_work_for_another(alice, bob) -> None:  # type: ignore[no-untyped-def]
    (a_client, _, a_csrf), (b_client, _, _) = alice, bob
    assert b_client.post("/api/auth/logout", headers={"X-CSRF-Token": a_csrf}).status_code == 403
    assert a_client.get("/api/auth/me").status_code == 200


@pytest.mark.parametrize("headers", [{"Origin": "https://evil.example"}, {"Origin": "null"}, {"Origin": ""},
                                     {"Referer": "https://evil.example/page"}])
def test_cross_site_state_changes_are_refused(db_session: Session, headers: dict[str, str]) -> None:
    client = TestClient(make_client(db_session).app)  # no default Origin
    r = client.post("/api/auth/login", json={"email": email(), "password": PASSWORD}, headers=headers)
    assert r.status_code == 403
    assert client.post("/api/auth/login", json={"email": email(), "password": PASSWORD}).status_code == 403  # no Origin
    ok = client.post("/api/auth/login", json={"email": email(), "password": PASSWORD},
                     headers={"Referer": "http://testserver/login"})
    assert ok.status_code == 401  # same-site Referer passes the check (then fails login normally)


def test_configured_frontend_origin_is_trusted(db_session: Session) -> None:
    client = TestClient(make_client(db_session, make_settings(csrf_trusted_origins="http://localhost:5173")).app)
    r = client.post("/api/auth/login", json={"email": email(), "password": PASSWORD}, headers={"Origin": "http://localhost:5173"})
    assert r.status_code == 401


def test_login_attempts_are_rate_limited(db_session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    client = make_client(db_session, make_settings(rate_limit_enabled=True, rate_limit_auth="3/minute"))
    codes = [client.post("/api/auth/login", json={"email": email(), "password": "wrong password!!"}).status_code for _ in range(4)]
    assert codes == [401, 401, 401, 429]
    # and per email address, whatever the client
    monkeypatch.setattr(auth_api, "_per_email", TokenBucketLimiter(Rate(2, 900)))
    address = email()
    codes = [make_client(db_session).post("/api/auth/login", json={"email": address, "password": "x"}).status_code for _ in range(3)]
    assert codes == [401, 401, 429]
    assert make_client(db_session).get("/api/auth/me").status_code == 401  # /me isn't in the strict group


def test_auth_logs_contain_no_credentials(db_session: Session, capsys: pytest.CaptureFixture[str]) -> None:
    client, address, csrf = signed_in(db_session)
    token = client.cookies.get(SESSION_COOKIE)
    make_client(db_session).post("/api/auth/login", json={"email": address, "password": "wrong password!!"})
    out = capsys.readouterr().out
    for secret in (PASSWORD, "wrong password!!", address, token, csrf):
        assert secret not in out
    assert "login_failed" in out and "login_succeeded" in out


# --- Account deletion ---------------------------------------------------------------------------------------------

def test_account_deletion_removes_everything_and_needs_the_password(db_session: Session, recipes: dict[str, Recipe], alice) -> None:  # type: ignore[no-untyped-def]
    client, address, csrf = alice
    h = {"X-CSRF-Token": csrf}
    client.put("/api/me/favorites/fixture-visible", headers=h)
    client.put("/api/me/meal-plan/2026-10-14/lunch", json={"note": "Dal"}, headers=h)
    user_id = db_session.scalars(select(UserAccount.id).where(UserAccount.email == address)).one()
    assert client.post("/api/auth/delete-account", json={"password": PASSWORD}).status_code == 403  # no CSRF token
    assert client.post("/api/auth/delete-account", json={"password": "wrong password!!"}, headers=h).status_code == 403
    r = client.post("/api/auth/delete-account", json={"password": PASSWORD}, headers=h)
    assert r.status_code == 204
    for model in (UserAccount, UserSession, FavoriteRecipe, MealPlanEntry):
        column = model.id if model is UserAccount else model.user_id
        assert db_session.scalar(select(func.count()).select_from(model).where(column == user_id)) == 0
    assert db_session.get(Recipe, recipes["visible"].id) is not None  # recipes are never deleted with a user
    assert client.get("/api/auth/me").status_code == 401
    assert make_client(db_session).post("/api/auth/login", json={"email": address, "password": PASSWORD}).status_code == 401


# --- Favorites ----------------------------------------------------------------------------------------------------

def test_favorites_add_list_remove_and_no_duplicates(recipes: dict[str, Recipe], alice) -> None:  # type: ignore[no-untyped-def]
    client, _, csrf = alice
    h = {"X-CSRF-Token": csrf}
    assert client.get("/api/me/favorites").json() == []
    assert client.put("/api/me/favorites/fixture-visible", headers=h).status_code == 204
    assert client.put("/api/me/favorites/fixture-visible", headers=h).status_code == 204  # idempotent
    saved = client.get("/api/me/favorites").json()
    assert [f["slug"] for f in saved] == ["fixture-visible"] and saved[0]["title"] == "Fixture visible"
    assert client.put("/api/me/favorites/fixture-visible").status_code == 403  # CSRF token required
    assert client.delete("/api/me/favorites/fixture-visible", headers=h).status_code == 204
    assert client.get("/api/me/favorites").json() == []


def test_hidden_recipes_cannot_be_favorited_or_revealed(db_session: Session, recipes: dict[str, Recipe], alice) -> None:  # type: ignore[no-untyped-def]
    client, _, csrf = alice
    h = {"X-CSRF-Token": csrf}
    hidden = client.put("/api/me/favorites/fixture-hidden", headers=h)
    missing = client.put("/api/me/favorites/no-such-recipe", headers=h)
    assert hidden.status_code == missing.status_code == 404 and hidden.json() == missing.json()
    # a favorite whose recipe later becomes hidden disappears from the list (and its title is never shown)
    client.put("/api/me/favorites/fixture-visible", headers=h)
    recipes["visible"].publication_status = "pending_review"
    db_session.flush()
    r = client.get("/api/me/favorites")
    assert r.json() == [] and "Fixture" not in r.text
    assert client.delete("/api/me/favorites/fixture-visible", headers=h).status_code == 204  # can still be removed


def test_favorites_are_private_to_each_user(db_session: Session, recipes: dict[str, Recipe], alice, bob) -> None:  # type: ignore[no-untyped-def]
    (a, _, a_csrf), (b, _, b_csrf) = alice, bob
    a.put("/api/me/favorites/fixture-visible", headers={"X-CSRF-Token": a_csrf})
    assert b.get("/api/me/favorites").json() == []
    assert b.delete("/api/me/favorites/fixture-visible", headers={"X-CSRF-Token": b_csrf}).status_code == 204
    assert [f["slug"] for f in a.get("/api/me/favorites").json()] == ["fixture-visible"]  # untouched by bob


# --- Meal plan ----------------------------------------------------------------------------------------------------

WEEK = {"start": "2026-10-12", "end": "2026-10-18"}


def test_meal_plan_create_update_list_delete(recipes: dict[str, Recipe], alice) -> None:  # type: ignore[no-untyped-def]
    client, _, csrf = alice
    h = {"X-CSRF-Token": csrf}
    r = client.put("/api/me/meal-plan/2026-10-14/lunch", json={"note": "  Lemon rice  "}, headers=h)
    assert r.status_code == 200 and r.json()["note"] == "Lemon rice" and r.json()["recipe"] is None
    r = client.put("/api/me/meal-plan/2026-10-14/dinner", json={"recipe_slug": "fixture-visible", "servings": 3}, headers=h)
    assert r.json()["recipe"] == {"slug": "fixture-visible", "title": "Fixture visible", "servings": 4} and r.json()["servings"] == 3
    r = client.put("/api/me/meal-plan/2026-10-14/lunch", json={"note": "Curd rice"}, headers=h)  # update in place
    plan = client.get("/api/me/meal-plan", params=WEEK).json()
    assert [(e["date"], e["slot"], e["note"]) for e in plan] == [("2026-10-14", "dinner", None), ("2026-10-14", "lunch", "Curd rice")]
    assert client.delete("/api/me/meal-plan/2026-10-14/lunch", headers=h).status_code == 204
    assert [e["slot"] for e in client.get("/api/me/meal-plan", params=WEEK).json()] == ["dinner"]
    assert client.request("DELETE", "/api/me/meal-plan", params=WEEK, headers=h).status_code == 204
    assert client.get("/api/me/meal-plan", params=WEEK).json() == []


@pytest.mark.parametrize(
    ("path", "body"),
    [("/api/me/meal-plan/2026-10-14/lunch", {}), ("/api/me/meal-plan/2026-10-14/lunch", {"note": "   "}),
     ("/api/me/meal-plan/2026-10-14/lunch", {"note": "x" * 81}), ("/api/me/meal-plan/2026-10-14/lunch", {"note": "x", "servings": 0}),
     ("/api/me/meal-plan/2026-10-14/lunch", {"note": "x", "servings": 51}), ("/api/me/meal-plan/2026-10-14/brunch", {"note": "x"}),
     ("/api/me/meal-plan/1999-12-31/lunch", {"note": "x"}), ("/api/me/meal-plan/not-a-date/lunch", {"note": "x"})],
)
def test_meal_plan_validation(alice, path: str, body: dict[str, object]) -> None:  # type: ignore[no-untyped-def]
    client, _, csrf = alice
    assert client.put(path, json=body, headers={"X-CSRF-Token": csrf}).status_code == 422


def test_meal_plan_ranges_are_bounded(alice) -> None:  # type: ignore[no-untyped-def]
    client, _, _ = alice
    assert client.get("/api/me/meal-plan", params={"start": "2026-10-18", "end": "2026-10-12"}).status_code == 422
    assert client.get("/api/me/meal-plan", params={"start": "2026-01-01", "end": "2026-12-31"}).status_code == 422


def test_meal_plan_rejects_and_never_reveals_hidden_recipes(db_session: Session, recipes: dict[str, Recipe], alice) -> None:  # type: ignore[no-untyped-def]
    client, _, csrf = alice
    h = {"X-CSRF-Token": csrf}
    assert client.put("/api/me/meal-plan/2026-10-14/lunch", json={"recipe_slug": "fixture-hidden"}, headers=h).status_code == 404
    client.put("/api/me/meal-plan/2026-10-14/lunch", json={"recipe_slug": "fixture-visible", "servings": 2}, headers=h)
    recipes["visible"].publication_status = "excluded"
    db_session.flush()
    r = client.get("/api/me/meal-plan", params=WEEK)
    entry = r.json()[0]
    assert entry["recipe"] is None and entry["recipe_unavailable"] is True and "Fixture" not in r.text


def test_meal_plans_are_private_to_each_user(recipes: dict[str, Recipe], alice, bob) -> None:  # type: ignore[no-untyped-def]
    (a, _, a_csrf), (b, _, b_csrf) = alice, bob
    a.put("/api/me/meal-plan/2026-10-14/lunch", json={"note": "Alice's lunch"}, headers={"X-CSRF-Token": a_csrf})
    assert b.get("/api/me/meal-plan", params=WEEK).json() == []
    hb = {"X-CSRF-Token": b_csrf}
    assert b.delete("/api/me/meal-plan/2026-10-14/lunch", headers=hb).status_code == 204
    assert b.request("DELETE", "/api/me/meal-plan", params=WEEK, headers=hb).status_code == 204
    b.put("/api/me/meal-plan/2026-10-14/lunch", json={"note": "Bob's lunch"}, headers=hb)  # same date and slot
    assert [e["note"] for e in a.get("/api/me/meal-plan", params=WEEK).json()] == ["Alice's lunch"]
    assert [e["note"] for e in b.get("/api/me/meal-plan", params=WEEK).json()] == ["Bob's lunch"]
    # alice's CSRF token can't be used with bob's session (or vice versa)
    assert b.put("/api/me/meal-plan/2026-10-15/lunch", json={"note": "x"}, headers={"X-CSRF-Token": a_csrf}).status_code == 403
