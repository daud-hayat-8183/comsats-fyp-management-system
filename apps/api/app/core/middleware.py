"""Security middleware: correlation IDs, security headers, and CSRF double-submit verification."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.security import constant_time_equals

ACCESS_COOKIE_NAME = "fyp_access"
REFRESH_COOKIE_NAME = "fyp_refresh"
CSRF_COOKIE_NAME = "fyp_csrf"
CSRF_HEADER_NAME = "x-csrf-token"

CSRF_EXEMPT_PATHS = frozenset(
    {
        "/api/v1/auth/login",
        "/api/v1/auth/forgot-password",
        "/api/v1/auth/reset-password",
        "/api/v1/auth/verify-email",
        "/api/v1/auth/accept-invite",
        "/api/v1/auth/student-registration/check",
        "/api/v1/auth/student-registration/complete",
        "/api/v1/health",
        "/api/v1/ready",
    }
)
STATE_CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


class SecurityHeadersAndCorrelationMiddleware(BaseHTTPMiddleware):
    """Attach correlation ID and OWASP security headers to every HTTP response."""

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        incoming_cid = request.headers.get("x-correlation-id")
        try:
            cid = uuid.UUID(incoming_cid) if incoming_cid else uuid.uuid4()
        except ValueError:
            cid = uuid.uuid4()
        request.state.correlation_id = cid

        response = await call_next(request)
        response.headers["X-Correlation-ID"] = str(cid)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["Cache-Control"] = "no-store"
        return response


class CsrfProtectionMiddleware(BaseHTTPMiddleware):
    """Enforce double-submit CSRF cookie/header check on cookie-authenticated mutations."""

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if (
            request.method in STATE_CHANGING_METHODS
            and request.url.path not in CSRF_EXEMPT_PATHS
            and (
                request.cookies.get(ACCESS_COOKIE_NAME)
                or request.cookies.get(REFRESH_COOKIE_NAME)
            )
        ):
            cookie_csrf = request.cookies.get(CSRF_COOKIE_NAME, "")
            header_csrf = request.headers.get(CSRF_HEADER_NAME, "")
            if not cookie_csrf or not header_csrf or not constant_time_equals(cookie_csrf, header_csrf):
                cid = getattr(request.state, "correlation_id", uuid.uuid4())
                return JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    content={
                        "type": "https://comsats-fyp.local/errors/csrf_failed",
                        "title": "Csrf Failed",
                        "status": 403,
                        "code": "csrf_failed",
                        "detail": "Missing or invalid CSRF token.",
                        "correlation_id": str(cid),
                    },
                )
        return await call_next(request)
