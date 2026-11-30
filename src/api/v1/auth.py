from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from src.core.database import get_db
from src.core.security import get_current_user, apply_no_cache_headers
from src.schemas.auth import (
    LoginRequest,
    ChangePasswordRequest,
    UserSession,
    AuthResponse,
    UserProfileResponse,
    ActionResponse,
)
from src.services.auth_service import (
    AuthService,
    InvalidCredentialsError,
    AccountLockedOutError,
)

router = APIRouter(prefix="/auth", tags=["Authentication API"])


@router.post("/login", response_model=AuthResponse)
def api_login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Authenticate user, create server-side session, set signed cookie, and return user profile."""
    auth_service = AuthService(db)
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")
    try:
        result = auth_service.login_with_session(
            payload.username,
            payload.password,
            client_ip=client_ip,
            user_agent=user_agent,
        )
    except AccountLockedOutError as exc:
        resp = JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            headers={"Retry-After": str(exc.retry_after_seconds)},
            content={
                "success": False,
                "data": None,
                "error": exc.message,
                "meta": {"retry_after_seconds": exc.retry_after_seconds},
            },
        )
        apply_no_cache_headers(resp)
        return resp
    except InvalidCredentialsError as exc:
        resp = JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "success": False,
                "data": None,
                "error": exc.message,
                "meta": {},
            },
        )
        apply_no_cache_headers(resp)
        return resp

    # Save server-side session reference + display profile to HTTP-Only session cookie
    request.session["session_token"] = result.session_token
    request.session["current_user"] = result.user.model_dump()

    return AuthResponse(
        success=True,
        data=result.user,
        error=None,
        meta={"message": "Đăng nhập thành công."},
    )


@router.post("/logout", response_model=ActionResponse)
def api_logout(request: Request, db: Session = Depends(get_db)):
    """Invalidate server-side session and clear HTTP-Only session cookie."""
    session_token = request.session.get("session_token")
    if isinstance(session_token, str):
        AuthService(db).logout_session(
            session_token,
            client_ip=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
        )
    request.session.clear()
    return ActionResponse(
        success=True,
        data={"message": "Đăng xuất thành công."},
        error=None,
        meta={},
    )


@router.get("/me", response_model=UserProfileResponse)
def api_get_current_user(current_user: UserSession = Depends(get_current_user)):
    """Retrieve profile of currently authenticated user."""
    return UserProfileResponse(
        success=True,
        data=current_user,
        error=None,
        meta={},
    )


@router.post("/change-password", response_model=ActionResponse)
def api_change_password(
    req: ChangePasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: UserSession = Depends(get_current_user),
):
    """Change current user's password (required on first login / after reset)."""
    AuthService(db).change_own_password(
        user_id=current_user.id,
        current_password=req.current_password,
        new_password=req.new_password,
        confirm_password=req.confirm_password,
    )
    if isinstance(request.session.get("current_user"), dict):
        request.session["current_user"]["must_change_password"] = False
    return ActionResponse(
        success=True,
        data={"message": "Đổi mật khẩu thành công."},
        error=None,
        meta={},
    )
