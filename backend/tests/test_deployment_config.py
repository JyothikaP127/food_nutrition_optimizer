"""C4: checks on render.yaml and the deployment assumptions, without contacting Render or any database."""

import json
import re
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from app.api.health import get_readiness_engine
from app.config import BACKEND_DIR, Settings
from app.main import create_app

REPO = BACKEND_DIR.parent
BLUEPRINT = yaml.safe_load((REPO / "render.yaml").read_text(encoding="utf-8"))
SERVICES = {s["name"]: s for s in BLUEPRINT["services"]}
API = SERVICES["food-intelligence-api"]
SITE = SERVICES["food-intelligence"]
FAKE_NEON = "postgresql+psycopg://u:p@ep-x-1-pooler.ap-southeast-1.aws.neon.tech/fi?sslmode=require"


def env(service: dict) -> dict[str, dict]:  # type: ignore[type-arg]
    return {v["key"]: v for v in service.get("envVars", [])}


def test_no_secret_values_in_the_blueprint() -> None:
    text = (REPO / "render.yaml").read_text(encoding="utf-8")
    assert not re.search(r"postgres(ql)?(\+psycopg)?://[^\s:/]+:[^\s@]+@", text)  # no credentials anywhere
    assert env(API)["DATABASE_URL"] == {"key": "DATABASE_URL", "sync": False}
    assert env(API)["GEMINI_API_KEY"] == {"key": "GEMINI_API_KEY", "sync": False}  # entered in the dashboard only
    for name in ("MIGRATION_DATABASE_URL", "TEST_DATABASE_URL"):  # never given to the running service
        assert name not in env(API)


def test_backend_service_matches_the_app() -> None:
    assert API["runtime"] == "python" and API["rootDir"] == "backend"
    assert API["healthCheckPath"] == "/api/health/ready"
    app = create_app(Settings(_env_file=None, environment="test"))  # type: ignore[call-arg]
    app.dependency_overrides[get_readiness_engine] = lambda: None
    probe = TestClient(app).get(API["healthCheckPath"])
    assert probe.status_code == 503 and probe.json()["database"] == "not_configured"  # exists, and fails closed
    assert API["startCommand"].startswith("uvicorn app.main:app ") and "--no-access-log" in API["startCommand"]
    assert "-c constraints.txt" in API["buildCommand"] and (BACKEND_DIR / "constraints.txt").exists()
    assert env(API)["PYTHON_VERSION"]["value"].startswith("3.11.")
    assert "preDeployCommand" not in API or API.get("plan") != "free"  # Render runs it on paid plans only


def test_blueprint_backend_environment_is_a_valid_production_configuration() -> None:
    values = {k.lower(): v["value"] for k, v in env(API).items() if "value" in v and k != "PYTHON_VERSION"}
    settings = Settings(_env_file=None, database_url=FAKE_NEON, **values)  # type: ignore[call-arg]
    assert settings.environment == "production" and settings.deployed
    assert settings.cors_origins == [] and not settings.allow_unapproved_recipe_sources
    assert settings.trusted_proxy_hops == 1 and settings.cookie_secure
    assert settings.gemini_model == "gemini-3.5-flash-lite" and settings.gemini_api_key is None  # the key is never in the file
    # the static site's actual Render URL (Render added the "-1ods" suffix; verified live in C7)
    assert settings.csrf_trusted_origins == ["https://food-intelligence-1ods.onrender.com"]


def test_static_site_routes_and_build() -> None:
    assert SITE["runtime"] == "static" and "rootDir" not in SITE
    assert SITE["staticPublishPath"] == "frontend/dist" and "npm run build" in SITE["buildCommand"]
    assert env(SITE)["VITE_API_BASE_URL"]["value"] == ""  # same-origin API
    routes = SITE["routes"]
    assert routes[0]["source"] == "/api/*" and routes[0]["destination"].endswith("/api/*")
    assert routes[0]["destination"].startswith("https://")
    assert routes[-1] == {"type": "rewrite", "source": "/*", "destination": "/index.html"}  # SPA fallback last


def test_node_version_satisfies_package_engines() -> None:
    engines = json.loads((REPO / "frontend" / "package.json").read_text(encoding="utf-8"))["engines"]["node"]
    version = tuple(int(x) for x in env(SITE)["NODE_VERSION"]["value"].split("."))
    low_major, low_minor, low_patch, high_major = (int(x) for x in re.fullmatch(r">=(\d+)\.(\d+)\.(\d+) <(\d+)", engines).groups())  # type: ignore[union-attr]
    assert (low_major, low_minor, low_patch) <= version and version[0] < high_major


def _site_headers() -> dict[str, str]:
    return {h["name"]: h["value"] for h in SITE["headers"] if h["path"] == "/*"}


def test_static_site_security_headers() -> None:
    headers = _site_headers()
    csp = headers["Content-Security-Policy"]
    assert "unsafe-inline" not in csp and "unsafe-eval" not in csp
    for directive in ("default-src 'self'", "script-src 'self'", "connect-src 'self'", "object-src 'none'",
                      "frame-ancestors 'none'", "base-uri 'self'"):
        assert directive in csp
    img_src = next(d for d in csp.split(";") if d.strip().startswith("img-src")).split()[1:]
    assert img_src == ["'self'", "data:", "https://www.themealdb.com"]  # TheMealDB thumbnails, nothing else external
    assert headers["X-Content-Type-Options"] == "nosniff" and headers["X-Frame-Options"] == "DENY"
    assert headers["Referrer-Policy"] and headers["Strict-Transport-Security"].startswith("max-age=")


@pytest.mark.parametrize("html", [REPO / "frontend" / "index.html"])
def test_frontend_has_no_inline_scripts_or_styles(html: Path) -> None:
    # A strict CSP (script-src 'self', no unsafe-inline) only works while the page has no inline code.
    text = html.read_text(encoding="utf-8")
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", text) and "<style" not in text and " style=" not in text
    fonts = re.findall(r'href="(https://[^/"]+)', text)
    csp = _site_headers()["Content-Security-Policy"]
    assert all(origin in csp or origin == "https://fonts.gstatic.com" for origin in fonts)
