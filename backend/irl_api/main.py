"""The irl. API application."""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import errors
from .auth.router import router as auth_router
from .config import get_settings
from .routers import admin, drops, events, health, me, signals, venues

DESCRIPTION = """
The irl. API: a live map of what's happening in Bengaluru.

JSON over HTTPS under /v1. Times are ISO 8601 in Asia/Kolkata, coordinates are WGS84
longitude and latitude, money is whole rupees. Signed-in calls send
`Authorization: Bearer <token>`. Every error is `{ "error": "machine_code", "message": "plain text" }`.
"""


PLACEHOLDERS = {"", "change-me", "change-me-too", "change-me-admin"}


def _check_secrets() -> None:
    """Outside dev and test, refuse to start with placeholder secrets."""
    s = get_settings()
    if s.env in ("dev", "test"):
        return
    weak = [name for name in ("jwt_secret", "otp_pepper") if getattr(s, name) in PLACEHOLDERS]
    if s.admin_api_key in PLACEHOLDERS - {""}:
        weak.append("admin_api_key")
    if weak:
        raise RuntimeError(f"Set real values for: {', '.join(n.upper() for n in weak)}")


def _install_pipeline() -> None:
    """Plug the pipeline's link reader into drop previews (P3) when the pipeline is installed."""
    try:
        from irl_pipeline.api_hook import install
    except ImportError:
        return
    install()


def create_app() -> FastAPI:
    logging.basicConfig(level=logging.INFO)
    _check_secrets()
    _install_pipeline()
    app = FastAPI(
        title="irl. API",
        version="0.1.0",
        description=DESCRIPTION,
        openapi_url="/v1/openapi.json",
        docs_url="/v1/docs",
        redoc_url=None,
    )
    s = get_settings()
    if s.cors_origins:
        app.add_middleware(CORSMiddleware, allow_origins=s.cors_origins, allow_methods=["*"], allow_headers=["*"])
    errors.install(app)
    for r in (
        health.router,
        auth_router,
        me.router,
        events.router,
        signals.router,
        venues.router,
        drops.router,
        admin.router,
    ):
        app.include_router(r)
    _add_bearer_scheme(app)
    return app


def _add_bearer_scheme(app: FastAPI) -> None:
    """Document Bearer auth in the OpenAPI file and mark which operations need it."""
    signed_in = {
        ("get", "/v1/me"),
        ("put", "/v1/events/{id}/signals/{type}"),
        ("delete", "/v1/events/{id}/signals/{type}"),
        ("post", "/v1/events/{id}/flags"),
        ("get", "/v1/me/saved"),
        ("post", "/v1/drops/preview"),
        ("post", "/v1/drops"),
    }
    optional = {("get", "/v1/events"), ("get", "/v1/events/{id}")}
    original = app.openapi

    def openapi():
        if app.openapi_schema:
            return app.openapi_schema
        schema = original()
        schema.setdefault("components", {}).setdefault("securitySchemes", {})["bearer"] = {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
        }
        schema["components"]["securitySchemes"]["adminKey"] = {"type": "apiKey", "in": "header", "name": "X-Admin-Key"}
        error_ref = {"$ref": "#/components/schemas/ErrorOut"}
        for path, ops in schema["paths"].items():
            for method, op in ops.items():
                # Bad input is a 400 with the standard error body here, not FastAPI's 422.
                r422 = op.get("responses", {}).get("422")
                if r422 and "HTTPValidationError" in str(r422):
                    del op["responses"]["422"]
                    op["responses"].setdefault(
                        "400",
                        {"description": "Bad input", "content": {"application/json": {"schema": error_ref}}},
                    )
                if (method, path) in signed_in:
                    op["security"] = [{"bearer": []}]
                elif (method, path) in optional:
                    op["security"] = [{}, {"bearer": []}]
                elif path.startswith("/v1/admin"):
                    op["security"] = [{"adminKey": []}]
                    for p in list(op.get("parameters", [])):
                        if p.get("name", "").lower() == "x-admin-key":
                            op["parameters"].remove(p)
        for name in ("HTTPValidationError", "ValidationError"):
            schema["components"]["schemas"].pop(name, None)
        app.openapi_schema = schema
        return schema

    app.openapi = openapi


app = create_app()
