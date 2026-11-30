import bcrypt
import hashlib
from typing import List, Optional, Callable
from urllib.parse import urlsplit
from fastapi import Request, HTTPException, status, Depends, FastAPI
from sqlalchemy.orm import Session
from src.core.database import get_db
from src.core.logging import get_logger
from src.schemas.auth import UserSession

logger = get_logger("security")


class AuthenticationRequiredError(Exception):
    """Raised when an unauthenticated or expired request attempts to access a protected resource."""

    def __init__(self, next_url: str = "/dashboard", expired: bool = False):
        self.next_url = next_url
        self.expired = expired
        super().__init__(
            "Phiên làm việc đã hết hạn, vui lòng đăng nhập lại."
            if expired
            else "Vui lòng đăng nhập để tiếp tục."
        )


class PermissionDeniedError(Exception):
    """Raised when an authenticated user lacks required roles."""

    def __init__(self, message: str = "Bạn không có quyền thực hiện thao tác này."):
        self.message = message
        super().__init__(self.message)


class PasswordChangeRequiredError(Exception):
    """Raised when a user with must_change_password=True accesses operational routes before changing password."""

    def __init__(self, message: str = "Bạn phải đổi mật khẩu lần đầu trước khi sử dụng hệ thống."):
        self.message = message
        super().__init__(self.message)


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    pwd_bytes = password.encode("utf-8")
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(pwd_bytes, salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception as e:
        logger.warning("Password verification failed with exception: %s", e)
        return False


def hash_session_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest of an opaque session token for server-side storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def sanitize_next_url(next_url: Optional[str], default: str = "/dashboard") -> str:
    """
    Allow strictly relative internal redirect paths (FR-009).
    Rejects external URLs, protocol-relative '//', backslashes, and control characters.
    """
    if not next_url:
        return default
    candidate = next_url.strip()
    if not candidate or "\\" in candidate or "\r" in candidate or "\n" in candidate:
        return default
    parsed = urlsplit(candidate)
    if parsed.scheme or parsed.netloc:
        return default
    if not candidate.startswith("/") or candidate.startswith("//"):
        return default
    return candidate


def _validate_session_with_db(request: Request, db: Session) -> Optional[UserSession]:
    """Validate server-side UserAuthSession and live DB User account/role state."""
    session_token = request.session.get("session_token")
    if not session_token or not isinstance(session_token, str):
        if request.session.get("current_user") is not None or request.session.get("session_token") is not None:
            request.session.clear()
        return None

    from src.services.auth_service import AuthService

    cached_dict = request.session.get("current_user")
    cached_role = cached_dict.get("role") if isinstance(cached_dict, dict) else None

    result = AuthService(db).validate_and_touch_session(
        session_token,
        cached_role=cached_role,
        client_ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    if result.user is None:
        request.session.clear()
        request.state.session_expired = bool(result.expired)
        return None

    user_dump = result.user.model_dump()
    if request.session.get("current_user") != user_dump:
        request.session["current_user"] = user_dump
    return result.user


def get_current_user_optional(
    request: Request,
    db: Optional[Session] = None,
) -> Optional[UserSession]:
    """Retrieve and validate live authenticated user session if present, else None."""
    if db is not None:
        return _validate_session_with_db(request, db)

    dep = get_db
    if getattr(request, "app", None) is not None:
        dep = request.app.dependency_overrides.get(get_db, get_db)
    gen = dep()
    active_db = next(gen)
    try:
        return _validate_session_with_db(request, active_db)
    finally:
        try:
            next(gen)
        except StopIteration:
            pass


_PASSWORD_CHANGE_EXEMPT_PATHS = {
    "/change-password",
    "/logout",
    "/api/v1/auth/change-password",
    "/api/v1/auth/logout",
    "/api/v1/auth/me",
}


def get_current_user(request: Request, db: Session = Depends(get_db)) -> UserSession:
    """Enforce active, non-expired, server-validated authentication session."""
    user = get_current_user_optional(request, db=db)
    if user is not None:
        if user.must_change_password and request.url.path not in _PASSWORD_CHANGE_EXEMPT_PATHS:
            is_api = request.url.path.startswith("/api/") or "application/json" in request.headers.get("accept", "")
            if is_api:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Bạn phải đổi mật khẩu lần đầu trước khi sử dụng hệ thống.",
                )
            raise PasswordChangeRequiredError()
        return user

    expired = bool(getattr(request.state, "session_expired", False))
    is_api = request.url.path.startswith("/api/") or "application/json" in request.headers.get("accept", "")
    if is_api:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=(
                "Phiên làm việc đã hết hạn, vui lòng đăng nhập lại."
                if expired
                else "Vui lòng đăng nhập để tiếp tục."
            ),
        )
    raise AuthenticationRequiredError(
        next_url=sanitize_next_url(str(request.url.path)),
        expired=expired,
    )


def apply_no_cache_headers(response) -> None:
    """
    Inject strict no-cache headers to prevent sensitive view caching (NFR-02).
    Ensures Back-Forward cache (bfcache) does not leak post-logout state.
    """
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate, private"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"


def setup_security_middleware(app: FastAPI) -> None:
    """Register HTTP middleware for security and cache headers on internal/auth routes."""
    @app.middleware("http")
    async def add_security_and_cache_headers(request: Request, call_next):
        response = await call_next(request)
        path = request.url.path
        if (
            path in ["/login", "/logout", "/change-password", "/dashboard", "/lookup"]
            or path.startswith("/admin/")
            or path.startswith("/trips")
            or path.startswith("/schedule")
            or path.startswith("/sales")
            or path.startswith("/rentals")
            or path.startswith("/warehouse")
            or path.startswith("/finance")
            or path.startswith("/api/v1/")
        ):
            apply_no_cache_headers(response)
        return response


def require_role(allowed_roles: List[str]) -> Callable:
    """Factory creating dependency to enforce RBAC permissions using live DB roles."""
    def role_checker(request: Request, user: UserSession = Depends(get_current_user)) -> UserSession:
        if not user.has_any_role(allowed_roles):
            logger.warning(
                "Access denied for user '%s' (roles: %s) on path %s. Allowed: %s",
                user.username,
                user.effective_roles,
                request.url.path,
                allowed_roles,
            )
            is_api = request.url.path.startswith("/api/") or "application/json" in request.headers.get("accept", "")
            if is_api:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Bạn không có quyền thực hiện thao tác này.",
                )
            raise PermissionDeniedError(message="Bạn không có quyền thực hiện thao tác này.")
        return user

    return role_checker
