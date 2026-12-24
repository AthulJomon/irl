"""Every error is { "error": "machine_code", "message": "plain text" } (API contract, Errors)."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class ApiError(Exception):
    def __init__(self, status: int, error: str, message: str, extra: dict | None = None):
        self.status = status
        self.error = error
        self.message = message
        self.extra = extra or {}


def bad_input(message: str, error: str = "bad_input") -> ApiError:
    return ApiError(400, error, message)


def not_signed_in() -> ApiError:
    return ApiError(401, "not_signed_in", "Sign in to do this.")


def not_found(what: str = "Event") -> ApiError:
    return ApiError(404, "not_found", f"{what} not found.")


def conflict(error: str, message: str) -> ApiError:
    return ApiError(409, error, message)


def rate_limited(message: str, error: str = "rate_limited") -> ApiError:
    return ApiError(429, error, message)


_DEFAULT_CODES = {
    400: "bad_input",
    401: "not_signed_in",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    422: "could_not_process",
    429: "rate_limited",
}


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError):
        return JSONResponse({"error": exc.error, "message": exc.message, **exc.extra}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", []) if p not in ("body", "query", "path"))
        msg = first.get("msg", "Invalid input.")
        return JSONResponse({"error": "bad_input", "message": f"{where}: {msg}" if where else msg}, status_code=400)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException):
        code = _DEFAULT_CODES.get(exc.status_code, "error")
        return JSONResponse({"error": code, "message": str(exc.detail)}, status_code=exc.status_code)
