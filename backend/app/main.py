import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app import __version__
from app.api import auth, external, foods, health, me, recipes
from app.config import Settings, get_settings
from app.db import DatabaseNotConfiguredError, MalformedDatabaseUrlError
from app.logging_config import configure_logging
from app.security import HardeningMiddleware, OriginCheckMiddleware, RateLimitMiddleware, RequestLimitsMiddleware

API_PREFIX = "/api"
# Cross-origin access stays read-only: accounts (C5) are used same-origin only (cookies, CSRF token, Origin check).
CORS_METHODS = ["GET"]
CORS_HEADERS = ["Accept", "Content-Type"]

log = logging.getLogger("app.errors")


def _request_id(request: Request) -> str | None:
    return request.scope.get("state", {}).get("request_id")


async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    # FastAPI's default echoes the submitted values ("input"). Return only where and what, never the values,
    # so future form fields (e.g. passwords) can't be reflected back or end up in client-side logs.
    errors = [{"loc": list(e.get("loc", ())), "msg": e.get("msg", ""), "type": e.get("type", "")} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errors})


async def database_error(request: Request, exc: Exception) -> JSONResponse:
    # The exception text can contain host names or SQL; it is only logged (redacted), never returned.
    log.error("database_error", exc_info=exc, extra={"fields": {"request_id": _request_id(request), "error": type(exc).__name__}})
    return JSONResponse(status_code=503, content={"detail": "Service temporarily unavailable", "request_id": _request_id(request)})


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()  # raises a safe, value-free error if a deployed configuration is unsafe
    configure_logging(settings)

    docs = settings.api_docs_enabled
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        debug=settings.debug,
        docs_url=f"{API_PREFIX}/docs" if docs else None,
        redoc_url=None,
        openapi_url=f"{API_PREFIX}/openapi.json" if docs else None,
    )
    app.add_exception_handler(RequestValidationError, validation_error)  # type: ignore[arg-type]
    for exc_type in (SQLAlchemyError, DatabaseNotConfiguredError, MalformedDatabaseUrlError):
        app.add_exception_handler(exc_type, database_error)

    # add_middleware wraps: the LAST one added is the OUTERMOST (see app/security.py for the order and why).
    app.add_middleware(RateLimitMiddleware, settings=settings)
    app.add_middleware(OriginCheckMiddleware, settings=settings)
    app.add_middleware(RequestLimitsMiddleware, settings=settings)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,  # explicit origins only; validated to be https:// when deployed
        allow_credentials=False,  # session cookies are same-origin only; never sent on cross-origin requests
        allow_methods=CORS_METHODS,
        allow_headers=CORS_HEADERS,
        max_age=600,
    )
    app.add_middleware(HardeningMiddleware, settings=settings)

    app.include_router(health.router, prefix=API_PREFIX)
    app.include_router(recipes.router, prefix=API_PREFIX)
    app.include_router(foods.router, prefix=API_PREFIX)
    app.include_router(auth.router, prefix=API_PREFIX)
    app.include_router(me.router, prefix=API_PREFIX)
    app.include_router(external.router, prefix=API_PREFIX)
    return app


app = create_app()
