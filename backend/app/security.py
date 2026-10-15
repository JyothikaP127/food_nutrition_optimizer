"""Request protection: security headers, size limits, in-process rate limiting and safe error responses.

All middleware here is pure ASGI. Order in app/main.py (outermost first):
    HardeningMiddleware   request id, one structured log line per request, security headers on EVERY response
                          (including 413/429/500), unhandled exceptions -> generic JSON 500 (never a traceback)
    CORSMiddleware        so that 413/429 responses still carry CORS headers the browser can read
    RequestLimitsMiddleware   414 for over-long URLs, 413 for over-large bodies (declared or streamed)
    OriginCheckMiddleware 403 for state-changing requests (POST/PUT/PATCH/DELETE) from an untrusted or missing Origin
    RateLimitMiddleware   429 with Retry-After, per client and per endpoint group

Rate-limit LIMITATIONS (also in docs/DEPLOYMENT.md): counters live in this process's memory. They are not shared
between instances or workers and reset on restart or deploy, so N instances allow N times the configured rate. That
is acceptable for the single free/starter instance this project runs; a shared store (e.g. Redis/Key Value) would be
needed for more. Clients are identified by a salted hash of their IP address (the salt is random per process), so
neither raw addresses nor anything reversible is kept or logged.
"""

import hashlib
import json
import logging
import secrets
import threading
import time
import uuid
from collections import OrderedDict
from collections.abc import Awaitable, Callable, MutableMapping
from dataclasses import dataclass
from typing import Any

from app.config import Settings

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

log = logging.getLogger("app.request")

# --- Security headers ---------------------------------------------------------------------------------------------

# The API only ever returns JSON: nothing may be framed, scripted or loaded from it.
API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
DOCS_PATHS = ("/api/docs", "/api/openapi.json", "/api/redoc")  # served only when not deployed (app/main.py)


def security_headers(settings: Settings, path: str) -> list[tuple[bytes, bytes]]:
    headers = [
        (b"x-content-type-options", b"nosniff"),
        (b"referrer-policy", b"no-referrer"),
        (b"x-frame-options", b"DENY"),
        (b"cross-origin-resource-policy", b"same-origin"),
        (b"permissions-policy", b"camera=(), microphone=(), geolocation=(), payment=()"),
    ]
    if not path.startswith(DOCS_PATHS):  # the local-only Swagger UI needs scripts from a CDN
        headers.append((b"content-security-policy", API_CSP.encode()))
    if settings.deployed:  # Render serves HTTPS only; tell browsers never to try plain HTTP
        headers.append((b"strict-transport-security", b"max-age=31536000"))
    return headers


def _json_response(status: int, body: dict[str, object], extra: list[tuple[bytes, bytes]] | None = None) -> tuple[Message, Message]:
    payload = json.dumps(body).encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(payload)).encode()), *(extra or [])]
    return {"type": "http.response.start", "status": status, "headers": headers}, {"type": "http.response.body", "body": payload}


_FINGERPRINT_SALT = secrets.token_bytes(16)  # per process: fingerprints can't be compared across restarts or reversed
_ADDRESS_HEADERS = (b"cf-connecting-ip", b"true-client-ip", b"x-real-ip", b"x-forwarded-for")


def _fingerprint(value: str) -> str:
    return hashlib.sha256(_FINGERPRINT_SALT + value.strip().encode()).hexdigest()[:8]


def address_fingerprints(scope: Scope) -> dict[str, object]:
    """Salted fingerprints of every client-address source, for the TRUSTED_PROXY_HOPS diagnosis. Never the values."""
    headers = {name: value.decode("latin-1") for name, value in scope.get("headers", []) if name in _ADDRESS_HEADERS}
    client = scope.get("client")
    result: dict[str, object] = {"peer": _fingerprint(client[0]) if client else None}
    for name in _ADDRESS_HEADERS[:-1]:
        result[name.decode()] = _fingerprint(headers[name]) if name in headers else None
    result["x-forwarded-for"] = [_fingerprint(part) for part in forwarded_entries(scope)]
    return result


def forwarded_entries(scope: Scope) -> list[str]:
    for name, value in scope.get("headers", []):
        if name == b"x-forwarded-for":
            return [part.strip() for part in value.decode("latin-1").split(",") if part.strip()]
    return []


class HardeningMiddleware:
    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app, self.settings = app, settings

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = uuid.uuid4().hex[:16]
        scope.setdefault("state", {})["request_id"] = request_id
        path = scope.get("path", "")
        extra = [*security_headers(self.settings, path), (b"x-request-id", request_id.encode())]
        status = 500
        started = False
        begin = time.perf_counter()

        async def send_wrapper(message: Message) -> None:
            nonlocal status, started
            if message["type"] == "http.response.start":
                started, status = True, message["status"]
                present = {name.lower() for name, _ in message.get("headers", [])}
                headers = list(message.get("headers", []))
                headers += [(n, v) for n, v in extra if n not in present]
                if b"cache-control" not in present:
                    headers.append((b"cache-control", b"no-store"))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            # Logged through the redacting formatter (app/logging_config.py); the client gets no details.
            log.exception("unhandled_exception", extra={"fields": {"request_id": request_id, "path": path}})
            if started:
                raise
            start, body = _json_response(500, {"detail": "Internal server error", "request_id": request_id})
            await send_wrapper(start)
            await send(body)
        finally:
            fields: dict[str, object] = {
                "request_id": request_id, "method": scope.get("method"), "path": path, "status": status,
                "duration_ms": round((time.perf_counter() - begin) * 1000, 1),
                # only the NUMBER of X-Forwarded-For entries, to help set TRUSTED_PROXY_HOPS; never the addresses
                "forwarded_entries": len(forwarded_entries(scope)),
            }
            if self.settings.log_client_ip_fingerprints:  # temporary diagnostic; see Settings
                fields["address_fingerprints"] = address_fingerprints(scope)
            log.info("request", extra={"fields": fields})


# --- Size limits --------------------------------------------------------------------------------------------------

class _BodyTooLarge(Exception):
    pass


class RequestLimitsMiddleware:
    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app, self.max_body, self.max_url = app, settings.max_request_body_bytes, settings.max_url_length

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        url_length = len(scope.get("raw_path") or scope.get("path", "").encode()) + len(scope.get("query_string", b""))
        if url_length > self.max_url:
            await self._reject(send, 414, "Request URL is too long")
            return
        for name, value in scope.get("headers", []):
            if name == b"content-length":
                try:
                    declared = int(value)
                except ValueError:
                    await self._reject(send, 400, "Invalid Content-Length")
                    return
                if declared > self.max_body:
                    await self._reject(send, 413, "Request body is too large")
                    return
        received = 0
        started = False

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_body:  # chunked or lying Content-Length
                    raise _BodyTooLarge
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, limited_receive, tracking_send)
        except _BodyTooLarge:
            if started:
                raise
            await self._reject(send, 413, "Request body is too large")

    @staticmethod
    async def _reject(send: Send, status: int, detail: str) -> None:
        start, body = _json_response(status, {"detail": detail})
        await send(start)
        await send(body)


# --- Cross-site request protection -------------------------------------------------------------------------------

UNSAFE_METHODS = ("POST", "PUT", "PATCH", "DELETE")


def _origin_of(url: str) -> str | None:
    scheme, sep, rest = url.partition("://")
    if not sep or not scheme or not rest:
        return None
    return f"{scheme.lower()}://{rest.split('/', 1)[0].lower()}"


class OriginCheckMiddleware:
    """Cookie-authenticated APIs must not accept state-changing requests from other sites. Browsers always send
    Origin on such requests (fetch/forms); it must be the API's own origin or one of CSRF_TRUSTED_ORIGINS (the
    deployed frontend). Without Origin, a same-site Referer is accepted; with neither, the request is refused.
    This protects login and registration too, which happen before a session (and its CSRF token) exists."""

    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        self.trusted = {o.lower().rstrip("/") for o in settings.csrf_trusted_origins}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("method") not in UNSAFE_METHODS or not scope.get("path", "").startswith("/api/"):
            await self.app(scope, receive, send)
            return
        headers = {name: value.decode("latin-1") for name, value in scope.get("headers", [])}
        own = f"{scope.get('scheme', 'http')}://{headers.get(b'host', '').lower()}"
        origin = headers.get(b"origin")
        claimed = _origin_of(origin) if origin and origin != "null" else (_origin_of(headers.get(b"referer", "")) if not origin else None)
        if claimed is None or (claimed != own and claimed not in self.trusted):
            start, body = _json_response(403, {"detail": "This request isn't allowed from this site."})
            await send(start)
            await send(body)
            return
        await self.app(scope, receive, send)


# --- Rate limiting ------------------------------------------------------------------------------------------------

PERIOD_SECONDS = {"second": 1, "minute": 60, "hour": 3600}


@dataclass(frozen=True)
class Rate:
    count: int
    seconds: int

    @classmethod
    def parse(cls, text: str) -> "Rate":
        count, _, period = text.partition("/")
        return cls(int(count), PERIOD_SECONDS[period])


class TokenBucketLimiter:
    """Per-key token buckets: `count` requests, refilled evenly over `seconds`. Memory is bounded by `max_keys`
    (least recently seen keys are dropped first, which can only ever reset a client's budget, never block)."""

    def __init__(self, rate: Rate, max_keys: int = 10_000, clock: Callable[[], float] = time.monotonic) -> None:
        self.rate, self.max_keys, self.clock = rate, max_keys, clock
        self._buckets: OrderedDict[str, tuple[float, float]] = OrderedDict()
        self._lock = threading.Lock()

    def hit(self, key: str) -> float:
        """Consume one token. Returns 0 if allowed, otherwise the seconds until the next token."""
        per_second = self.rate.count / self.rate.seconds
        now = self.clock()
        with self._lock:
            tokens, last = self._buckets.pop(key, (float(self.rate.count), now))
            tokens = min(float(self.rate.count), tokens + (now - last) * per_second)
            wait = 0.0
            if tokens >= 1:
                tokens -= 1
            else:
                wait = (1 - tokens) / per_second
            self._buckets[key] = (tokens, now)
            while len(self._buckets) > self.max_keys:
                self._buckets.popitem(last=False)
        return wait


def endpoint_group(method: str, path: str) -> str | None:
    """Which limit applies to a request (None = not limited)."""
    if method == "OPTIONS" or not path.startswith("/api/") or path.startswith("/api/health"):
        return None
    if path in ("/api/recipes/search", "/api/foods/search"):
        return "search"
    if path in ("/api/auth/login", "/api/auth/register", "/api/auth/delete-account"):
        return "auth"  # password checks: the strictest limit (/api/auth/me runs on every page load: default group)
    if path == "/api/ai/recipes":
        return "ai"  # each call spends Gemini quota: the strictest limits
    if path == "/api/mealdb/search":
        return "search"
    if path == "/api/ingredients" or path.startswith(("/api/recipes/", "/api/foods/", "/api/mealdb/")):
        return "lookup"
    return "default"


class RejectionLog:
    """Logs rate-limit refusals without letting a flood multiply log lines: at most one `rate_limited` line per
    (group, limit) every `interval` seconds, carrying how many refusals were left unlogged since the previous line.
    Every request still gets its own `request` line (status 429) from HardeningMiddleware. Memory: one entry per
    (group, limit) pair, so at most 10."""

    def __init__(self, interval: float = 10.0, clock: Callable[[], float] = time.monotonic) -> None:
        self.interval, self.clock = interval, clock
        self._state: dict[tuple[str, str], tuple[float, int]] = {}
        self._lock = threading.Lock()

    def refused(self, group: str, limit: str) -> None:
        now = self.clock()
        with self._lock:
            last, unlogged = self._state.get((group, limit), (float("-inf"), 0))
            if now - last < self.interval:
                self._state[(group, limit)] = (last, unlogged + 1)
                return
            self._state[(group, limit)] = (now, 0)
        log.warning("rate_limited", extra={"fields": {"group": group, "limit": limit, "unlogged_since_last": unlogged}})


class RateLimitMiddleware:
    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app, self.settings = app, settings
        self.enabled = settings.rate_limit_enabled
        self.limiters = {
            "search": TokenBucketLimiter(Rate.parse(settings.rate_limit_search)),
            "lookup": TokenBucketLimiter(Rate.parse(settings.rate_limit_lookup)),
            "auth": TokenBucketLimiter(Rate.parse(settings.rate_limit_auth)),
            "default": TokenBucketLimiter(Rate.parse(settings.rate_limit_default)),
            "ai": TokenBucketLimiter(Rate.parse(settings.rate_limit_ai)),
        }
        # One bucket per group for the whole service (see Settings.rate_limit_service_*): needs no client identity
        self.service_limiters = {
            "search": TokenBucketLimiter(Rate.parse(settings.rate_limit_service_search), max_keys=1),
            "lookup": TokenBucketLimiter(Rate.parse(settings.rate_limit_service_lookup), max_keys=1),
            "auth": TokenBucketLimiter(Rate.parse(settings.rate_limit_service_auth), max_keys=1),
            "default": TokenBucketLimiter(Rate.parse(settings.rate_limit_service_default), max_keys=1),
            "ai": TokenBucketLimiter(Rate.parse(settings.rate_limit_service_ai), max_keys=1),
        }
        self.rejections = RejectionLog()
        self._salt = secrets.token_bytes(16)

    def client_key(self, scope: Scope) -> str:
        hops = self.settings.trusted_proxy_hops
        entries = forwarded_entries(scope)
        if hops and len(entries) >= hops:
            address = entries[-hops]  # the address added by the outermost proxy we trust; earlier ones can be forged
        else:
            client = scope.get("client")
            address = client[0] if client else "unknown"
        return hashlib.sha256(self._salt + address.encode()).hexdigest()[:24]

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        group = endpoint_group(scope.get("method", ""), scope.get("path", "")) if scope["type"] == "http" else None
        if not self.enabled or group is None:
            await self.app(scope, receive, send)
            return
        # Per client first: a client already over its own limit doesn't use up the budget everyone shares.
        wait = self.limiters[group].hit(self.client_key(scope))
        limit = "client"
        if wait <= 0:
            wait, limit = self.service_limiters[group].hit("service"), "service"
        if wait > 0:
            # which limit refused (never the address), rate-limited itself: shows whether the service budget is reached
            self.rejections.refused(group, limit)
            retry = str(max(1, int(wait + 0.999)))
            start, body = _json_response(
                429, {"detail": "Too many requests. Please wait a moment and try again."}, [(b"retry-after", retry.encode())]
            )
            await send(start)
            await send(body)
            return
        await self.app(scope, receive, send)
