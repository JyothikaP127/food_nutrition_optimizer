"""A minimal JSON-over-HTTPS helper on the standard library (no extra runtime dependency).

Errors are reported as ProviderError with a coarse `kind` and, where relevant, the HTTP status. Their messages never
contain the URL, headers or body, because URLs (TheMealDB key) and headers (Gemini key) can carry credentials.
"""

import json
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Literal

ErrorKind = Literal["not_configured", "timeout", "unavailable", "quota", "auth", "bad_response", "blocked"]
MAX_RESPONSE_BYTES = 2 * 1024 * 1024  # provider answers are small; refuse anything absurd


class ProviderError(Exception):
    def __init__(self, kind: ErrorKind, status: int | None = None) -> None:
        super().__init__(kind if status is None else f"{kind} (HTTP {status})")
        self.kind, self.status = kind, status


# fetch_json(url, *, method, headers, body, timeout) -> parsed JSON. Tests replace it; nothing in tests goes online.
FetchJson = Callable[..., object]


def fetch_json(url: str, *, method: str = "GET", headers: dict[str, str] | None = None, body: object = None,
               timeout: float = 10.0) -> object:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, method=method, headers={
        "Accept": "application/json", "User-Agent": "FoodIntelligence/1.0 (coursework project)",
        **({"Content-Type": "application/json"} if data is not None else {}), **(headers or {}),
    })
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 (fixed https base URLs only)
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        raise ProviderError(_kind_for_status(exc.code), exc.code) from None
    except TimeoutError:  # socket.timeout is an alias of TimeoutError
        raise ProviderError("timeout") from None
    except urllib.error.URLError as exc:
        raise ProviderError("timeout" if isinstance(exc.reason, TimeoutError) else "unavailable") from None
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ProviderError("bad_response")
    try:
        return json.loads(raw) if raw.strip() else None
    except (ValueError, UnicodeDecodeError):
        raise ProviderError("bad_response") from None


def _kind_for_status(status: int) -> ErrorKind:
    if status == 429:
        return "quota"
    if status in (401, 403):
        return "auth"
    return "unavailable"
