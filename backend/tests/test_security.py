"""C4: security headers, CORS, rate limiting, request-size limits, safe errors and secret redaction.

Each test builds its own app with explicit settings (no .env, no real database). Database failures are simulated by
overriding the session dependency; nothing here connects to a database.
"""

import json
from collections.abc import Iterator

import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.config import Settings
from app.db import get_session
from app.logging_config import JsonFormatter, Redactor
from app.main import create_app
from app.security import Rate, TokenBucketLimiter, endpoint_group

SECRET = "VerySecret123"
NEON_POOLED = f"postgresql+psycopg://neon_user:{SECRET}@ep-x-123-pooler.eu-central-1.aws.neon.tech/fi?sslmode=require"
FRONTEND = "https://food-intelligence.onrender.com"


def make_settings(**kwargs: object) -> Settings:
    kwargs.setdefault("environment", "test")
    kwargs.setdefault("rate_limit_enabled", True)  # conftest switches limits off for the shared app only
    return Settings(_env_file=None, **kwargs)  # type: ignore[call-arg]


def production(**kwargs: object) -> Settings:
    kwargs.setdefault("database_url", NEON_POOLED)
    kwargs.setdefault("cors_origins", FRONTEND)
    kwargs.setdefault("csrf_trusted_origins", FRONTEND)
    return make_settings(environment="production", **kwargs)


def client_for(settings: Settings, failing_db: bool = False) -> TestClient:
    app = create_app(settings)
    if failing_db:
        def broken_session() -> Iterator[None]:
            # what psycopg reports for an unreachable server: host and credentials in the message
            cause = Exception(f'connection to server at "ep-x-123-pooler" password={SECRET}')
            raise OperationalError(f"connect to {NEON_POOLED}", {}, cause)
            yield  # pragma: no cover
        app.dependency_overrides[get_session] = broken_session
    return TestClient(app, raise_server_exceptions=False)


# --- Security headers ---------------------------------------------------------------------------------------------

def test_api_responses_carry_security_headers() -> None:
    r = client_for(make_settings()).get("/api/health")
    assert r.status_code == 200
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-store" and r.headers["x-request-id"]
    assert "strict-transport-security" not in r.headers  # local http: no HSTS


def test_hsts_and_no_docs_when_deployed() -> None:
    c = client_for(production())
    assert c.get("/api/health").headers["strict-transport-security"] == "max-age=31536000"
    assert c.get("/api/docs").status_code == 404 and c.get("/api/openapi.json").status_code == 404
    assert client_for(make_settings(environment="development")).get("/api/openapi.json").status_code == 200


def test_error_responses_also_carry_security_headers() -> None:
    c = client_for(make_settings())
    for r in (c.get("/api/does-not-exist"), c.get("/api/" + "x" * 3000)):
        assert r.status_code in (404, 414) and r.headers["x-content-type-options"] == "nosniff"


# --- CORS ---------------------------------------------------------------------------------------------------------

def test_cors_allows_only_configured_origins_and_methods() -> None:
    c = client_for(production())
    ok = c.get("/api/health", headers={"Origin": FRONTEND})
    assert ok.headers["access-control-allow-origin"] == FRONTEND
    assert "access-control-allow-credentials" not in ok.headers
    evil = c.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in evil.headers
    preflight = c.options("/api/recipes/search", headers={"Origin": FRONTEND, "Access-Control-Request-Method": "DELETE"})
    assert preflight.status_code == 400  # only GET is allowed
    preflight = c.options("/api/recipes/search", headers={"Origin": FRONTEND, "Access-Control-Request-Method": "GET",
                                                          "Access-Control-Request-Headers": "X-Custom"})
    assert preflight.status_code == 400  # only Accept and Content-Type


@pytest.mark.parametrize("origins", ["*", "http://food.example", "https://localhost:5173", f"{FRONTEND},*"])
def test_unsafe_cors_origins_are_refused_when_deployed(origins: str) -> None:
    with pytest.raises(ValueError, match="CORS_ORIGINS may only list https://"):
        production(cors_origins=origins)


def test_same_origin_deployment_may_disable_cors() -> None:
    assert production(cors_origins="").cors_origins == []


# --- Rate limiting ------------------------------------------------------------------------------------------------

def test_search_is_rate_limited_with_429_and_retry_after() -> None:
    c = client_for(make_settings(rate_limit_search="2/minute"), failing_db=True)
    codes = [c.get("/api/recipes/search", params={"ingredient": "rice"}).status_code for _ in range(3)]
    assert codes == [503, 503, 429]  # the database is "down", but the limiter still counts and stops the third
    limited = c.get("/api/foods/search", params={"q": "rice"}, headers={"Origin": "http://localhost:5173"})
    assert limited.status_code == 429 and int(limited.headers["retry-after"]) >= 1
    assert limited.json() == {"detail": "Too many requests. Please wait a moment and try again."}
    assert limited.headers["access-control-allow-origin"] == "http://localhost:5173"  # readable by the frontend
    assert limited.headers["x-content-type-options"] == "nosniff"
    assert c.get("/api/health").status_code == 200 and c.get("/api/health/ready").status_code != 429  # exempt


def test_rate_limits_are_per_client_and_forwarded_for_is_trusted_only_as_configured() -> None:
    settings = make_settings(rate_limit_lookup="1/minute", trusted_proxy_hops=1)
    c = client_for(settings, failing_db=True)
    assert c.get("/api/ingredients", params={"q": "ri"}, headers={"X-Forwarded-For": "203.0.113.1"}).status_code == 503
    assert c.get("/api/ingredients", params={"q": "ri"}, headers={"X-Forwarded-For": "203.0.113.1"}).status_code == 429
    assert c.get("/api/ingredients", params={"q": "ri"}, headers={"X-Forwarded-For": "203.0.113.2"}).status_code == 503
    # a client can't escape its limit by prepending a fake address: only the last (proxy-added) entry counts
    spoof = {"X-Forwarded-For": "198.51.100.9, 203.0.113.1"}
    assert c.get("/api/ingredients", params={"q": "ri"}, headers=spoof).status_code == 429
    # with no trusted proxies, X-Forwarded-For is ignored entirely
    c0 = client_for(make_settings(rate_limit_lookup="1/minute"), failing_db=True)
    c0.get("/api/ingredients", params={"q": "ri"}, headers={"X-Forwarded-For": "203.0.113.1"})
    assert c0.get("/api/ingredients", params={"q": "ri"}, headers={"X-Forwarded-For": "203.0.113.2"}).status_code == 429


def test_token_bucket_refills_and_bounds_memory() -> None:
    now = [0.0]
    limiter = TokenBucketLimiter(Rate.parse("2/minute"), max_keys=3, clock=lambda: now[0])
    assert limiter.hit("a") == 0 and limiter.hit("a") == 0
    assert limiter.hit("a") == pytest.approx(30)  # one token every 30 s
    now[0] = 30.0
    assert limiter.hit("a") == 0
    for key in "bcdef":
        limiter.hit(key)
    assert len(limiter._buckets) == 3


@pytest.mark.parametrize(
    ("method", "path", "group"),
    [("GET", "/api/recipes/search", "search"), ("GET", "/api/foods/search", "search"), ("GET", "/api/ingredients", "lookup"),
     ("GET", "/api/recipes/x/nutrition", "lookup"), ("GET", "/api/foods/1/nutrition", "lookup"), ("POST", "/api/auth/login", "auth"),
     ("GET", "/api/health/ready", None), ("OPTIONS", "/api/recipes/search", None), ("GET", "/index.html", None)],
)
def test_endpoint_groups(method: str, path: str, group: str | None) -> None:
    assert endpoint_group(method, path) == group


def test_invalid_rate_setting_is_refused() -> None:
    with pytest.raises(ValueError, match="60/minute"):
        make_settings(rate_limit_search="lots")


# --- Request size -------------------------------------------------------------------------------------------------

def test_oversized_bodies_and_urls_are_refused() -> None:
    app = create_app(make_settings(max_request_body_bytes=1024))

    @app.post("/api/test-upload")  # stands in for future POST endpoints (accounts, meal plans)
    async def upload(request: Request) -> dict[str, int]:
        return {"received": len(await request.body())}

    c = TestClient(app, headers={"Origin": "http://testserver"})  # same-origin POSTs (see the Origin check)
    assert c.post("/api/test-upload", content=b"x" * 2048).status_code == 413  # declared Content-Length

    def chunks() -> Iterator[bytes]:
        yield b"x" * 800
        yield b"x" * 800

    assert c.post("/api/test-upload", content=chunks()).status_code == 413  # streamed, no Content-Length
    assert c.post("/api/test-upload", content=b"x" * 100).json() == {"received": 100}  # small bodies pass
    long_query = {"ingredient": ["a" * 60] * 40}
    assert c.get("/api/recipes/search", params=long_query).status_code == 414


# --- Safe errors and redaction ------------------------------------------------------------------------------------

def test_database_failure_is_503_without_details_and_logs_are_redacted(capsys: pytest.CaptureFixture[str]) -> None:
    c = client_for(production(), failing_db=True)
    r = c.get("/api/recipes/search", params={"ingredient": "rice"})
    assert r.status_code == 503 and r.json()["detail"] == "Service temporarily unavailable"
    assert SECRET not in r.text and "neon" not in r.text and "Traceback" not in r.text
    server_lines = [line for line in capsys.readouterr().out.splitlines() if '"logger": "app.' in line]
    logs = "\n".join(server_lines)
    assert "database_error" in logs and "OperationalError" in logs  # useful for debugging...
    assert SECRET not in logs and "ep-x-123-pooler.eu-central-1.aws.neon.tech" not in logs  # ...without secrets
    assert "rice" not in logs  # no query strings in request logs
    for line in filter(None, logs.splitlines()):
        json.loads(line)  # structured: one JSON object per line


def test_unhandled_exceptions_return_generic_json() -> None:
    settings = make_settings()
    app = create_app(settings)

    @app.get("/api/boom")
    def boom() -> None:
        raise RuntimeError(f"internal detail {SECRET}")

    r = TestClient(app, raise_server_exceptions=False).get("/api/boom")
    assert r.status_code == 500 and r.json()["detail"] == "Internal server error" and r.json()["request_id"]
    assert SECRET not in r.text and r.headers["x-content-type-options"] == "nosniff"


def test_validation_errors_do_not_echo_input() -> None:
    r = client_for(make_settings()).get("/api/recipes/search", params={"max_minutes": f"x{SECRET}"})
    assert r.status_code == 422 and SECRET not in r.text
    assert set(r.json()["detail"][0]) == {"loc", "msg", "type"}


def test_redactor_masks_configured_and_generic_secrets() -> None:
    redact = Redactor(production(migration_database_url=NEON_POOLED.replace("-pooler", "")))
    text = (f"url={NEON_POOLED} host ep-x-123.eu-central-1.aws.neon.tech other=postgresql://bob:hunter2@db.example/x "
            f"dsn: password='hunter3' token=abc123 api_key: k-9")
    out = redact(text)
    for leaked in (SECRET, "hunter2", "hunter3", "abc123", "k-9", "ep-x-123"):
        assert leaked not in out
    assert "[database-url]" in out and "bob:***@" in out


def test_json_formatter_redacts_tracebacks() -> None:
    import logging

    formatter = JsonFormatter(Redactor(production()))
    try:
        raise ValueError(f"failed for {NEON_POOLED}")
    except ValueError:
        import sys
        record = logging.LogRecord("t", logging.ERROR, __file__, 1, "boom", None, sys.exc_info())
    line = formatter.format(record)
    assert SECRET not in line and "Traceback" in json.loads(line)["exception"]


# --- C7: opt-in client-address diagnostic (for choosing TRUSTED_PROXY_HOPS on Render) ----------------------------

def test_address_fingerprints_are_off_by_default_and_never_contain_addresses(capsys: pytest.CaptureFixture[str]) -> None:
    headers = {"X-Forwarded-For": "203.0.113.5, 198.51.100.7", "CF-Connecting-IP": "203.0.113.5"}
    client_for(make_settings()).get("/api/health", headers=headers)
    assert "address_fingerprints" not in capsys.readouterr().out  # off unless explicitly enabled
    client_for(make_settings(log_client_ip_fingerprints=True)).get("/api/health", headers=headers)
    line = next(json.loads(x) for x in capsys.readouterr().out.splitlines() if '"logger": "app.request"' in x)
    fp = line["address_fingerprints"]
    assert "203.0.113.5" not in json.dumps(line) and "198.51.100.7" not in json.dumps(line)
    assert len(fp["x-forwarded-for"]) == 2 and fp["cf-connecting-ip"] == fp["x-forwarded-for"][0]  # same value, same fingerprint
    assert fp["true-client-ip"] is None and fp["x-real-ip"] is None and len(fp["peer"]) == 8


def test_fingerprints_depend_on_a_per_process_salt(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.security as security

    first = security._fingerprint("203.0.113.5")
    monkeypatch.setattr(security, "_FINGERPRINT_SALT", b"another-salt-xyz")
    assert security._fingerprint("203.0.113.5") != first and len(first) == 8


@pytest.mark.parametrize("trusted_proxy_hops", [0, 1])
def test_the_diagnostic_does_not_change_rate_limiting(trusted_proxy_hops: int) -> None:
    """Logging only: the same requests are limited identically with the diagnostic on or off."""
    requests = [{"X-Forwarded-For": "203.0.113.1"}, {"X-Forwarded-For": "203.0.113.1"},
                {"X-Forwarded-For": "203.0.113.9"}, {"X-Forwarded-For": "198.51.100.7, 203.0.113.1"}, {}]

    def codes(diagnostic: bool) -> list[int]:
        c = client_for(make_settings(rate_limit_lookup="1/minute", trusted_proxy_hops=trusted_proxy_hops,
                                     log_client_ip_fingerprints=diagnostic), failing_db=True)
        return [c.get("/api/ingredients", params={"q": "ri"}, headers=h).status_code for h in requests]

    assert codes(True) == codes(False)
