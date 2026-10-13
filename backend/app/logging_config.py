"""Structured logging that never writes secrets.

Every log line, including exception tracebacks, is redacted after formatting:
  * the configured database URLs and their password, user and host are replaced by placeholders;
  * any "scheme://user:password@" credentials and "password=..." pairs are masked, whatever their source.
Request logs (app/security.py) contain method, path, status, timing and a request id: never query strings,
headers, cookies, IP addresses or request bodies. Uvicorn's own access log is turned off for the same reason.
"""

import json
import logging
import re
import sys
from datetime import UTC, datetime

from sqlalchemy.engine import make_url

from app.config import Settings

_URL_CREDENTIALS = re.compile(r"(?P<scheme>[a-zA-Z][a-zA-Z0-9+.-]*://)(?P<user>[^:/@\s]+):(?P<pw>[^@\s]+)@")
_KEY_VALUE_SECRET = re.compile(r"(?i)\b(password|passwd|pwd|secret|token|api[_-]?key)\s*[=:]\s*(\"[^\"]*\"|'[^']*'|[^\s,;&)]+)")


class Redactor:
    def __init__(self, settings: Settings | None = None) -> None:
        self.replacements: list[tuple[str, str]] = []
        for url in (settings.database_url, settings.migration_database_url) if settings else ():
            if not url:
                continue
            self.replacements.append((url, "[database-url]"))
            try:
                parsed = make_url(url)
            except Exception:  # a malformed URL is still masked as a whole above
                continue
            if parsed.password:
                self.replacements.append((str(parsed.password), "[redacted]"))
            if parsed.host and parsed.host not in ("localhost", "127.0.0.1"):
                self.replacements.append((parsed.host, "[database-host]"))
            if parsed.username:
                self.replacements.append((f"user={parsed.username}", "user=[redacted]"))
        # longest first, so a full URL is replaced before its parts
        self.replacements.sort(key=lambda pair: len(pair[0]), reverse=True)

    def __call__(self, text: str) -> str:
        for secret, placeholder in self.replacements:
            if secret:
                text = text.replace(secret, placeholder)
        text = _URL_CREDENTIALS.sub(lambda m: f"{m['scheme']}{m['user']}:***@", text)
        return _KEY_VALUE_SECRET.sub(lambda m: f"{m.group(1)}=***", text)


class JsonFormatter(logging.Formatter):
    def __init__(self, redact: Redactor) -> None:
        super().__init__()
        self.redact = redact

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, object] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        entry.update(getattr(record, "fields", {}) or {})
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return self.redact(json.dumps(entry, default=str))


class TextFormatter(logging.Formatter):
    def __init__(self, redact: Redactor) -> None:
        super().__init__("%(asctime)s %(levelname)s %(name)s: %(message)s")
        self.redact = redact

    def format(self, record: logging.LogRecord) -> str:
        line = super().format(record)
        fields = getattr(record, "fields", None)
        return self.redact(f"{line} {json.dumps(fields, default=str)}" if fields else line)


_HANDLER_NAME = "food-intelligence"


def configure_logging(settings: Settings) -> logging.Handler:
    """Install one redacting handler on the root logger (idempotent) and route uvicorn's loggers through it."""
    redact = Redactor(settings)
    handler = logging.StreamHandler(sys.stdout)
    handler.set_name(_HANDLER_NAME)
    handler.setFormatter(JsonFormatter(redact) if settings.log_format == "json" else TextFormatter(redact))
    root = logging.getLogger()
    for existing in [h for h in root.handlers if h.get_name() == _HANDLER_NAME]:
        root.removeHandler(existing)
    root.addHandler(handler)
    root.setLevel(settings.log_level)
    for name in ("uvicorn", "uvicorn.error"):
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True
    access = logging.getLogger("uvicorn.access")  # logs client addresses and full query strings
    access.handlers.clear()
    access.propagate = False
    access.disabled = True
    return handler
