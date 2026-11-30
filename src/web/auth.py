from typing import Optional
from fastapi import APIRouter, Request, Depends, Form, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session
from src.core.config import settings
from src.core.database import get_db
from src.core.templates import templates
from src.core.security import (
    get_current_user,
    get_current_user_optional,
    apply_no_cache_headers,
    sanitize_next_url,
)
from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.schemas.auth import UserSession
from src.services.auth_service import (
    AuthService,
    InvalidCredentialsError,
    AccountLockedOutError,
)

router = APIRouter(tags=["Auth Web"])


@router.get("/login", response_class=HTMLResponse)
def login_page(
    request: Request,
    next: Optional[str] = None,
    logged_out: Optional[bool] = None,
    expired: Optional[bool] = None,
    db: Session = Depends(get_db),
):
    """Render Login Page with active session awareness, timeout notice, and safe next_url."""
    current_user = get_current_user_optional(request, db=db)
    safe_next = sanitize_next_url(next, default="/dashboard")

    response = templates.TemplateResponse(
        request=request,
        name="auth/login.html",
        context={
            "next_url": safe_next,
            "logged_out": bool(logged_out),
            "expired": bool(expired),
            "error_message": None,
            "username": "",
            "current_user": current_user,
            "show_demo_credentials": settings.SHOW_DEMO_CREDENTIALS,
        },
    )
    apply_no_cache_headers(response)
    return response


@router.post("/login", response_class=HTMLResponse)
def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    next_url: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    """Process Login form submission."""
    auth_service = AuthService(db)
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")
    try:
        result = auth_service.login_with_session(
            username,
            password,
            client_ip=client_ip,
            user_agent=user_agent,
        )
    except AccountLockedOutError as exc:
        response = templates.TemplateResponse(
            request=request,
            name="auth/login.html",
            context={
                "next_url": sanitize_next_url(next_url, default="/dashboard"),
                "logged_out": False,
                "expired": False,
                "error_message": exc.message,
                "username": username,
                "current_user": None,
                "show_demo_credentials": settings.SHOW_DEMO_CREDENTIALS,
            },
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            headers={"Retry-After": str(exc.retry_after_seconds)},
        )
        apply_no_cache_headers(response)
        return response
    except InvalidCredentialsError as exc:
        response = templates.TemplateResponse(
            request=request,
            name="auth/login.html",
            context={
                "next_url": sanitize_next_url(next_url, default="/dashboard"),
                "logged_out": False,
                "expired": False,
                "error_message": exc.message,
                "username": username,
                "current_user": None,
                "show_demo_credentials": settings.SHOW_DEMO_CREDENTIALS,
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
        apply_no_cache_headers(response)
        return response

    user_session = result.user
    request.session["session_token"] = result.session_token
    request.session["current_user"] = user_session.model_dump()
    if user_session.must_change_password:
        return RedirectResponse(url="/change-password", status_code=status.HTTP_303_SEE_OTHER)
    default_target = "/admin/public-contents" if user_session.role == "ADM" else "/dashboard"
    safe_next = sanitize_next_url(next_url, default=default_target)
    if safe_next in ["/login", "/dashboard"]:
        target = "/dashboard" if safe_next == "/dashboard" and user_session.role != "ADM" else default_target
    else:
        target = safe_next
    return RedirectResponse(url=target, status_code=status.HTTP_303_SEE_OTHER)


@router.get("/logout")
def logout_view(request: Request, db: Session = Depends(get_db)):
    """Revoke server-side session, clear cookie, and redirect to login page (NFR-02)."""
    session_token = request.session.get("session_token")
    if isinstance(session_token, str):
        AuthService(db).logout_session(
            session_token,
            client_ip=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
        )
    request.session.clear()
    response = RedirectResponse(url="/login?logged_out=true", status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie(
        key=settings.SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="lax",
    )
    apply_no_cache_headers(response)
    return response


@router.get("/change-password", response_class=HTMLResponse)
def change_password_page(
    request: Request,
    current_user: UserSession = Depends(get_current_user),
):
    response = templates.TemplateResponse(
        request=request,
        name="auth/change_password.html",
        context={
            "current_user": current_user,
            "error_message": None,
            "success_message": None,
        },
    )
    apply_no_cache_headers(response)
    return response


@router.post("/change-password", response_class=HTMLResponse)
def change_password_submit(
    request: Request,
    current_password: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...),
    db: Session = Depends(get_db),
    current_user: UserSession = Depends(get_current_user),
):
    try:
        AuthService(db).change_own_password(
            user_id=current_user.id,
            current_password=current_password,
            new_password=new_password,
            confirm_password=confirm_password,
        )
    except (BusinessRuleViolationError, EntityNotFoundError) as exc:
        resp = templates.TemplateResponse(
            request=request,
            name="auth/change_password.html",
            context={
                "current_user": current_user,
                "error_message": exc.message,
                "success_message": None,
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
        apply_no_cache_headers(resp)
        return resp

    if isinstance(request.session.get("current_user"), dict):
        request.session["current_user"]["must_change_password"] = False
    target = "/admin/users" if current_user.has_any_role(["ADM"]) else "/dashboard"
    return RedirectResponse(url=target, status_code=status.HTTP_303_SEE_OTHER)
