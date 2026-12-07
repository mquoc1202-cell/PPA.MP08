from urllib.parse import urlencode
from typing import Any, List, Optional
from fastapi import FastAPI, Request, status, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.exceptions import RequestValidationError
from src.core.logging import get_logger
from src.core.templates import templates
from src.core.security import (
    AuthenticationRequiredError,
    PasswordChangeRequiredError,
    PermissionDeniedError,
    get_current_user_optional,
    sanitize_next_url,
    apply_no_cache_headers,
)

logger = get_logger("exception_handler")

class DomainException(Exception):
    """Base class for all domain-level exceptions."""
    def __init__(self, message: str):
        self.message = message
        super().__init__(self.message)

class EntityNotFoundError(DomainException):
    """Raised when an entity is not found in repository."""
    pass

class BusinessRuleViolationError(DomainException):
    """Raised when a business rule constraint is violated."""
    pass

class ConflictError(DomainException):
    """Raised when an operation conflicts with existing state."""
    pass

class RateLimitExceededError(DomainException):
    """Raised when a public endpoint exceeds its configured request rate limit (NFR-12)."""
    def __init__(self, message: str, retry_after_seconds: int = 600):
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds

class ScheduleConflictError(ConflictError):
    """Raised when an operation conflicts with future or in-progress bookings."""
    def __init__(self, message: str, conflicting_bookings: Optional[List[dict]] = None):
        super().__init__(message)
        self.conflicting_bookings = conflicting_bookings or []

# Convenient Aliases
NotFoundException = EntityNotFoundError
BusinessRuleException = BusinessRuleViolationError
ScheduleConflictException = ScheduleConflictError

def register_exception_handlers(app: FastAPI) -> None:
    """Registers centralized exception handlers to guarantee masked errors and standard responses."""

    @app.exception_handler(AuthenticationRequiredError)
    async def auth_required_handler(request: Request, exc: AuthenticationRequiredError):
        is_api = request.url.path.startswith("/api/") or "application/json" in request.headers.get("accept", "")
        if is_api:
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={
                    "success": False,
                    "data": None,
                    "error": str(exc),
                    "meta": {"expired": bool(exc.expired)},
                }
            )
        safe_next = sanitize_next_url(exc.next_url)
        query_params = {}
        if exc.expired:
            query_params["expired"] = "true"
        if safe_next and safe_next not in ["/", "/login", "/dashboard"]:
            query_params["next"] = safe_next
        target = f"/login?{urlencode(query_params)}" if query_params else "/login"
        resp = RedirectResponse(url=target, status_code=status.HTTP_303_SEE_OTHER)
        apply_no_cache_headers(resp)
        return resp

    @app.exception_handler(PasswordChangeRequiredError)
    async def password_change_required_handler(request: Request, exc: PasswordChangeRequiredError):
        is_api = request.url.path.startswith("/api/") or "application/json" in request.headers.get("accept", "")
        if is_api:
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={
                    "success": False,
                    "data": None,
                    "error": exc.message,
                    "meta": {"must_change_password": True},
                },
            )
        resp = RedirectResponse(url="/change-password", status_code=status.HTTP_303_SEE_OTHER)
        apply_no_cache_headers(resp)
        return resp

    @app.exception_handler(PermissionDeniedError)
    async def permission_denied_handler(request: Request, exc: PermissionDeniedError):
        is_api = request.url.path.startswith("/api/") or "application/json" in request.headers.get("accept", "")
        if is_api:
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={
                    "success": False,
                    "data": None,
                    "error": exc.message,
                    "meta": {}
                }
            )
        live_user = get_current_user_optional(request)
        resp = templates.TemplateResponse(
            request=request,
            name="error/403.html",
            context={
                "error_message": exc.message,
                "current_user": live_user,
            },
            status_code=status.HTTP_403_FORBIDDEN
        )
        apply_no_cache_headers(resp)
        return resp

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException):
        is_api = request.url.path.startswith("/api/") or "application/json" in request.headers.get("accept", "")
        if not is_api:
            if exc.status_code == status.HTTP_401_UNAUTHORIZED:
                safe_next = sanitize_next_url(request.url.path)
                target = f"/login?{urlencode({'next': safe_next})}" if safe_next not in ["/", "/login", "/dashboard"] else "/login"
                return RedirectResponse(url=target, status_code=status.HTTP_303_SEE_OTHER)
            if exc.status_code == status.HTTP_403_FORBIDDEN:
                live_user = get_current_user_optional(request)
                return templates.TemplateResponse(
                    request=request,
                    name="error/403.html",
                    context={
                        "error_message": exc.detail,
                        "current_user": live_user,
                    },
                    status_code=status.HTTP_403_FORBIDDEN
                )
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "success": False,
                "data": None,
                "error": exc.detail,
                "meta": {}
            }
        )

    @app.exception_handler(EntityNotFoundError)
    async def entity_not_found_handler(request: Request, exc: EntityNotFoundError):
        logger.warning(f"Entity not found: {exc.message} on path {request.url.path}")
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={
                "success": False,
                "data": None,
                "error": exc.message,
                "meta": {}
            }
        )

    @app.exception_handler(ScheduleConflictError)
    async def schedule_conflict_handler(request: Request, exc: ScheduleConflictError):
        logger.warning(f"Schedule conflict on {request.url.path}: {exc.message}")
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "success": False,
                "data": {
                    "conflicting_bookings": exc.conflicting_bookings
                },
                "error": exc.message,
                "meta": {}
            }
        )

    @app.exception_handler(ConflictError)
    async def conflict_handler(request: Request, exc: ConflictError):
        logger.warning(f"Conflict on {request.url.path}: {exc.message}")
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "success": False,
                "data": None,
                "error": exc.message,
                "meta": {}
            }
        )

    @app.exception_handler(BusinessRuleViolationError)
    async def business_rule_handler(request: Request, exc: BusinessRuleViolationError):
        logger.warning(f"Business rule violation on {request.url.path}: {exc.message}")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "success": False,
                "data": None,
                "error": exc.message,
                "meta": {}
            }
        )

    @app.exception_handler(RateLimitExceededError)
    async def rate_limit_handler(request: Request, exc: RateLimitExceededError):
        logger.warning(f"Rate limit exceeded on {request.url.path}: {exc.message}")
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            headers={"Retry-After": str(exc.retry_after_seconds)},
            content={
                "success": False,
                "data": None,
                "error": exc.message,
                "meta": {"retry_after_seconds": exc.retry_after_seconds},
            }
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        first_error = exc.errors()[0] if exc.errors() else {}
        loc = " -> ".join(str(l) for l in first_error.get("loc", []))
        msg = first_error.get("msg", "Dữ liệu yêu cầu không hợp lệ.")
        error_detail = f"{loc}: {msg}" if loc else msg
        logger.warning(f"Validation error on {request.url.path}: {error_detail}")
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "success": False,
                "data": {"validation_errors": jsonable_encoder(exc.errors())},
                "error": error_detail,
                "meta": {}
            }
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.error(f"Unhandled server error on {request.url.path}: {exc}", exc_info=True)
        if not request.url.path.startswith("/api/") and "text/html" in request.headers.get("accept", ""):
            try:
                live_user = get_current_user_optional(request)
            except Exception:
                live_user = None
            return templates.TemplateResponse(
                request=request,
                name="error/500.html",
                context={
                    "error_message": "Có lỗi xảy ra trong quá trình xử lý, vui lòng thử lại sau.",
                    "current_user": live_user,
                },
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "success": False,
                "data": None,
                "error": "Có lỗi xảy ra, vui lòng thử lại sau.",
                "meta": {}
            }
        )
