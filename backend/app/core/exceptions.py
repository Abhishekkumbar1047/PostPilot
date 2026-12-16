"""Custom domain exceptions and global FastAPI exception handlers."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import get_logger, request_id_ctx

logger = get_logger(__name__)


class AppException(Exception):
    """Base application exception rendered into the standard API error envelope."""

    def __init__(
        self,
        detail: str,
        error_code: str = "APP_ERROR",
        status_code: int = status.HTTP_400_BAD_REQUEST,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(detail)
        self.detail = detail
        self.error_code = error_code
        self.status_code = status_code
        self.headers = headers


class BadRequestError(AppException):
    """Raised when a client request violates business rules."""

    def __init__(self, detail: str, error_code: str = "BAD_REQUEST") -> None:
        super().__init__(detail=detail, error_code=error_code, status_code=status.HTTP_400_BAD_REQUEST)


class UnauthorizedError(AppException):
    """Raised when authentication credentials are missing or invalid."""

    def __init__(self, detail: str = "Authentication required.", error_code: str = "UNAUTHORIZED") -> None:
        super().__init__(
            detail=detail,
            error_code=error_code,
            status_code=status.HTTP_401_UNAUTHORIZED,
            headers={"WWW-Authenticate": "Bearer"},
        )


class ForbiddenError(AppException):
    """Raised when the caller lacks permission for an action."""

    def __init__(self, detail: str = "Permission denied.", error_code: str = "FORBIDDEN") -> None:
        super().__init__(detail=detail, error_code=error_code, status_code=status.HTTP_403_FORBIDDEN)


class NotFoundError(AppException):
    """Raised when a requested entity does not exist."""

    def __init__(self, detail: str, error_code: str = "RESOURCE_NOT_FOUND") -> None:
        super().__init__(detail=detail, error_code=error_code, status_code=status.HTTP_404_NOT_FOUND)


class ConflictError(AppException):
    """Raised on uniqueness or state conflicts (e.g., duplicate persona name)."""

    def __init__(self, detail: str, error_code: str = "RESOURCE_CONFLICT") -> None:
        super().__init__(detail=detail, error_code=error_code, status_code=status.HTTP_409_CONFLICT)


class RateLimitError(AppException):
    """Raised when a caller exceeds configured rate limits."""

    def __init__(
        self,
        detail: str = "Too many requests. Please slow down and try again shortly.",
        error_code: str = "RATE_LIMIT_EXCEEDED",
        retry_after: int = 60,
    ) -> None:
        super().__init__(
            detail=detail,
            error_code=error_code,
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            headers={"Retry-After": str(max(1, retry_after))},
        )


class ExternalServiceError(AppException):
    """Raised when an upstream LLM provider fails."""

    def __init__(self, detail: str, error_code: str = "EXTERNAL_SERVICE_ERROR") -> None:
        super().__init__(detail=detail, error_code=error_code, status_code=status.HTTP_502_BAD_GATEWAY)


class ServiceUnavailableError(AppException):
    """Raised when a required subsystem (DB, FAISS, Local LoRA) is unavailable."""

    def __init__(self, detail: str, error_code: str = "SERVICE_UNAVAILABLE") -> None:
        super().__init__(
            detail=detail,
            error_code=error_code,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )


def _sanitize_validation_errors(errors: list[Any]) -> list[dict[str, Any]]:
    """Ensure Pydantic error dictionaries contain only JSON-serializable values."""
    sanitized: list[dict[str, Any]] = []
    for err in errors:
        entry = dict(err)
        if "ctx" in entry and isinstance(entry["ctx"], dict):
            entry["ctx"] = {k: str(v) for k, v in entry["ctx"].items()}
        sanitized.append(entry)
    return sanitized


def register_exception_handlers(app: FastAPI) -> None:
    """Register uniform JSON error handlers on the FastAPI application."""

    @app.exception_handler(AppException)
    async def app_exception_handler(_request: Request, exc: AppException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail, "error_code": exc.error_code},
            headers=exc.headers,
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": detail, "error_code": f"HTTP_{exc.status_code}"},
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422),
            content={
                "detail": "Request validation failed.",
                "error_code": "VALIDATION_ERROR",
                "errors": _sanitize_validation_errors(list(exc.errors())),
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", "-")
        token = request_id_ctx.set(request_id)
        try:
            logger.exception(
                "Unhandled exception during %s %s: %s",
                request.method,
                request.url.path,
                exc,
            )
        finally:
            request_id_ctx.reset(token)

        headers = {"X-Request-ID": request_id} if request_id != "-" else None
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "detail": "An unexpected internal server error occurred.",
                "error_code": "INTERNAL_SERVER_ERROR",
            },
            headers=headers,
        )
