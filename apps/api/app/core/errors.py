"""Structured RFC 7807 error responses with strict zero-leakage guarantees."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, IntegrityError

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Domain-level error mapped deterministically to safe HTTP responses."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        code: str = "bad_request",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details


def _correlation_id(request: Request) -> str:
    cid = getattr(request.state, "correlation_id", None)
    return str(cid) if cid else str(uuid.uuid4())


def _problem_response(
    request: Request,
    *,
    status_code: int,
    code: str,
    detail: str,
    errors: Any | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {
        "type": f"https://comsats-fyp.local/errors/{code}",
        "title": code.replace("_", " ").title(),
        "status": status_code,
        "code": code,
        "detail": detail,
        "correlation_id": _correlation_id(request),
    }
    if errors is not None:
        body["errors"] = errors
    return JSONResponse(status_code=status_code, content=body)


def register_exception_handlers(app: FastAPI) -> None:
    """Attach safe exception handlers preventing stack/SQL/credential leaks."""

    @app.exception_handler(AppError)
    async def _handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return _problem_response(
            request,
            status_code=exc.status_code,
            code=exc.code,
            detail=exc.message,
            errors=exc.details,
        )

    @app.exception_handler(HTTPException)
    async def _handle_http_error(request: Request, exc: HTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else "Request could not be completed."
        return _problem_response(
            request,
            status_code=exc.status_code,
            code=f"http_{exc.status_code}",
            detail=detail,
        )

    @app.exception_handler(RequestValidationError)
    async def _handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        safe_errors = [
            {
                "field": ".".join(str(p) for p in err.get("loc", []) if p != "body"),
                "message": err.get("msg", "Invalid input"),
                "type": err.get("type", "validation_error"),
            }
            for err in exc.errors()
        ]
        return _problem_response(
            request,
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="validation_error",
            detail="Request validation failed.",
            errors=safe_errors,
        )

    @app.exception_handler(IntegrityError)
    async def _handle_integrity_error(request: Request, exc: IntegrityError) -> JSONResponse:
        cid = _correlation_id(request)
        logger.warning("Database integrity violation [%s]: %s", cid, type(exc.orig).__name__)
        return _problem_response(
            request,
            status_code=status.HTTP_409_CONFLICT,
            code="conflict",
            detail="Operation conflicts with existing records or database constraints.",
        )

    @app.exception_handler(DBAPIError)
    async def _handle_dbapi_error(request: Request, exc: DBAPIError) -> JSONResponse:
        cid = _correlation_id(request)
        msg = str(exc.orig) if exc.orig else ""
        # Surface safe PostgreSQL domain trigger errors cleanly without SQL internals
        if any(
            kw in msg
            for kw in (
                "cannot finalize",
                "max_group_size",
                "supervisor_capacity",
                "out of rubric bounds",
                "is locked",
                "immutable",
                "append-only",
                "NULL raw_max",
                "grade_bands",
                "full-time DMS",
            )
        ):
            safe_line = msg.splitlines()[0][:240]
            return _problem_response(
                request,
                status_code=status.HTTP_409_CONFLICT,
                code="policy_constraint_violation",
                detail=safe_line,
            )
        logger.error("Database execution error [%s]: %s", cid, type(exc).__name__)
        return _problem_response(
            request,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="database_error",
            detail="An unexpected database error occurred.",
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        cid = _correlation_id(request)
        logger.exception("Unhandled error [%s]: %s", cid, type(exc).__name__)
        return _problem_response(
            request,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="internal_server_error",
            detail="An internal error occurred. Reference correlation_id for support.",
        )
