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


# --- C7: service-wide budgets (no trustworthy per-visitor address exists behind Render's proxies) ---------------

def _lookup(c: TestClient, headers: dict[str, str] | None = None) -> int:
    return c.get("/api/ingredients", params={"q": "ri"}, headers=headers or {}).status_code


def test_rotating_last_hop_escapes_the_client_limit_but_not_the_service_budget() -> None:
    """The production failure: Render's last X-Forwarded-For entry changes per request, so every request got a fresh
    per-client bucket and nothing was ever limited (45 concurrent searches, all 200)."""
    c = client_for(make_settings(rate_limit_lookup="2/minute", rate_limit_service_lookup="5/minute",
                                 trusted_proxy_hops=1), failing_db=True)
    codes = [_lookup(c, {"X-Forwarded-For": f"203.0.113.7, 10.0.0.{i}"}) for i in range(7)]
    assert codes == [503] * 5 + [429] * 2  # per-client never triggers (new key each time); the service budget does
    limited = c.get("/api/ingredients", params={"q": "ri"}, headers={"X-Forwarded-For": "10.0.0.99"})
    assert int(limited.headers["retry-after"]) >= 1
    assert limited.json() == {"detail": "Too many requests. Please wait a moment and try again."}


@pytest.mark.parametrize("trusted_proxy_hops", [0, 1, 3, 5])  # 5 = the validated maximum
def test_proxy_chain_length_does_not_change_the_service_budget(trusted_proxy_hops: int) -> None:
    # frontend path (6 entries), direct path (3 entries), and shorter or missing chains all share one budget
    chains = ["a, b, c, d, e, f", "x, y, z", "p", "", "q, r, s, t, u, v"]
    c = client_for(make_settings(rate_limit_service_lookup="4/minute", trusted_proxy_hops=trusted_proxy_hops),
                   failing_db=True)
    codes = [_lookup(c, {"X-Forwarded-For": chain} if chain else {}) for chain in chains]
    assert codes == [503] * 4 + [429]


def test_forged_identity_headers_cannot_escape_the_service_budget() -> None:
    c = client_for(make_settings(rate_limit_service_lookup="3/minute", trusted_proxy_hops=1), failing_db=True)
    forged = [
        {"X-Forwarded-For": "198.51.100.1"},
        {"CF-Connecting-IP": "198.51.100.2", "True-Client-IP": "198.51.100.2"},
        {"X-Real-IP": "198.51.100.3", "X-Forwarded-For": "198.51.100.3, 198.51.100.4"},
        {"X-Forwarded-For": "198.51.100.5", "CF-Connecting-IP": "198.51.100.6"},
    ]
    assert [_lookup(c, h) for h in forged] == [503, 503, 503, 429]


@pytest.mark.parametrize("value", ["", " , ", "not-an-ip", "unknown", "x" * 300, "203.0.113.1:99999, [::1"])
def test_missing_or_invalid_forwarded_values_are_still_counted(value: str) -> None:
    c = client_for(make_settings(rate_limit_service_lookup="2/minute", trusted_proxy_hops=1), failing_db=True)
    assert [_lookup(c, {"X-Forwarded-For": value}) for _ in range(3)] == [503, 503, 429]


def test_requests_refused_per_client_do_not_use_up_the_shared_budget() -> None:
    c = client_for(make_settings(rate_limit_lookup="1/minute", rate_limit_service_lookup="3/minute",
                                 trusted_proxy_hops=1), failing_db=True)
    noisy = {"X-Forwarded-For": "203.0.113.1"}
    assert [_lookup(c, noisy) for _ in range(5)] == [503, 429, 429, 429, 429]  # 1 shared token used, not 5
    assert _lookup(c, {"X-Forwarded-For": "203.0.113.2"}) == 503
    assert _lookup(c, {"X-Forwarded-For": "203.0.113.3"}) == 503
    assert _lookup(c, {"X-Forwarded-For": "203.0.113.4"}) == 429  # now the shared budget (3) is spent


def test_service_budgets_are_per_group_and_skip_health_checks() -> None:
    c = client_for(make_settings(rate_limit_service_lookup="1/minute", rate_limit_service_search="1/minute"),
                   failing_db=True)
    assert [_lookup(c), _lookup(c)] == [503, 429]
    assert c.get("/api/recipes/search", params={"ingredient": "rice"}).status_code == 503  # its own budget
    assert all(c.get(p).status_code != 429 for p in ("/api/health", "/api/health/ready", "/api/health"))


def test_a_flood_of_refusals_logs_one_line_without_addresses(capsys: pytest.CaptureFixture[str]) -> None:
    c = client_for(make_settings(rate_limit_service_lookup="1/minute", trusted_proxy_hops=1), failing_db=True)
    for i in range(30):  # 1 allowed, 29 refused
        _lookup(c, {"X-Forwarded-For": f"203.0.113.{i + 50}"})
    out = capsys.readouterr().out
    lines = [json.loads(x) for x in out.splitlines() if '"rate_limited"' in x]
    assert len(lines) == 1 and lines[0]["group"] == "lookup" and lines[0]["limit"] == "service"
    assert "203.0.113." not in out  # no address in any log line (request lines included)


def test_rejection_log_reports_unlogged_refusals_per_interval(caplog: pytest.LogCaptureFixture) -> None:
    from app.security import RejectionLog

    now = [0.0]
    rejections = RejectionLog(interval=10, clock=lambda: now[0])
    with caplog.at_level("WARNING", logger="app.request"):
        for t in (0, 1, 2, 3, 10.5, 11, 25):
            now[0] = t
            rejections.refused("search", "service")
        rejections.refused("search", "client")  # another (group, limit) pair has its own interval
    fields = [r.fields for r in caplog.records if r.getMessage() == "rate_limited"]  # type: ignore[attr-defined]
    assert [(f["limit"], f["unlogged_since_last"]) for f in fields] == [
        ("service", 0), ("service", 3), ("service", 1), ("client", 0)]


def test_token_bucket_is_exact_under_concurrent_threads() -> None:
    """The service bucket is one shared key: with a frozen clock, 64 threads hitting it at once get exactly
    `count` tokens, never more (the lock makes read-modify-write atomic)."""
    import threading

    limiter = TokenBucketLimiter(Rate.parse("25/minute"), max_keys=1, clock=lambda: 100.0)
    barrier, allowed, lock = threading.Barrier(64), [], threading.Lock()

    def worker() -> None:
        barrier.wait()
        for _ in range(4):
            ok = limiter.hit("service") == 0
            with lock:
                allowed.append(ok)

    threads = [threading.Thread(target=worker) for _ in range(64)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(allowed) == 256 and sum(allowed) == 25


def test_concurrent_requests_through_the_app_share_one_service_budget() -> None:
    """The production failure, concurrently: 40 simultaneous requests, each looking like a new client (rotating last
    hop, 6-entry chain like the frontend path), against a service budget of 12: exactly 12 pass."""
    import asyncio

    import httpx

    c = client_for(make_settings(rate_limit_lookup="2/minute", rate_limit_service_lookup="12/minute",
                                 trusted_proxy_hops=1), failing_db=True)

    async def burst() -> list[int]:
        transport = httpx.ASGITransport(app=c.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            responses = await asyncio.gather(*(
                client.get("/api/ingredients", params={"q": "ri"},
                           headers={"X-Forwarded-For": f"a, b, c, d, e, 10.1.{i}.1"}) for i in range(40)))
        return [r.status_code for r in responses]

    codes = asyncio.run(burst())
    assert codes.count(503) == 12 and codes.count(429) == 28  # 503 = allowed through to the (broken) database


def test_service_budget_defaults_match_the_documentation() -> None:
    from app.config import BACKEND_DIR

    s = make_settings()
    defaults = {"search": s.rate_limit_service_search, "lookups": s.rate_limit_service_lookup,
                "accounts": s.rate_limit_service_auth, "everything else": s.rate_limit_service_default}
    assert defaults == {"search": "240/minute", "lookups": "1200/minute", "accounts": "60/minute",
                        "everything else": "3000/minute"}
    guide = (BACKEND_DIR.parent / "docs" / "DEPLOYMENT.md").read_text(encoding="utf-8")
    for group, rate in defaults.items():
        count = int(rate.split("/")[0])
        assert f"| {group} | {count:,}/min |" in guide, group
    assert s.rate_limit_service_ai == "30/hour" and "| AI recipe generation | 30/hour |" in guide
    assert s.rate_limit_ai == "5/minute" and "| AI recipe generation | 5/min |" in guide
    example = (BACKEND_DIR / ".env.example").read_text(encoding="utf-8")
    for name, rate in (("SEARCH", s.rate_limit_service_search), ("LOOKUP", s.rate_limit_service_lookup),
                       ("AUTH", s.rate_limit_service_auth), ("DEFAULT", s.rate_limit_service_default),
                       ("AI", s.rate_limit_service_ai)):
        assert f"RATE_LIMIT_SERVICE_{name}={rate}\n" in example


def test_disabled_rate_limiting_also_disables_service_budgets() -> None:
    c = client_for(make_settings(rate_limit_enabled=False, rate_limit_service_lookup="1/minute"), failing_db=True)
    assert [_lookup(c) for _ in range(3)] == [503, 503, 503]


@pytest.mark.parametrize("name", ["rate_limit_service_search", "rate_limit_service_lookup",
                                  "rate_limit_service_auth", "rate_limit_service_default"])
@pytest.mark.parametrize("value", ["lots", "0/minute", "-5/minute", "10/day", "10", "/minute", "1.5/minute"])
def test_service_budget_settings_are_validated(name: str, value: str) -> None:
    with pytest.raises(ValueError):
        make_settings(**{name: value})


def test_health_options_and_non_api_paths_are_never_limited() -> None:
    c = client_for(make_settings(rate_limit_default="1/minute", rate_limit_service_default="1/minute",
                                 rate_limit_service_lookup="1/minute"), failing_db=True)
    for _ in range(5):
        assert c.get("/api/health").status_code == 200
        assert c.get("/api/health/ready").status_code != 429
        assert c.options("/api/ingredients").status_code != 429
