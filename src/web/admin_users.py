from typing import List, Optional
from fastapi import APIRouter, Depends, Form, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import BusinessRuleViolationError, ConflictError, EntityNotFoundError
from src.core.security import apply_no_cache_headers, require_role
from src.core.templates import templates
from src.models.user import UserRole
from src.schemas.admin_user import (
    VALID_ROLES,
    AdminUserCreateRequest,
    AdminUserLockRequest,
    AdminUserResetPasswordRequest,
    AdminUserRolesUpdateRequest,
)
from src.schemas.auth import UserSession
from src.services.admin_user_service import AdminUserService

router = APIRouter(prefix="/admin/users", tags=["Admin Users Web (ADM-02)"])


def _get_service(db: Session = Depends(get_db)) -> AdminUserService:
    return AdminUserService(db)


@router.get("", response_class=HTMLResponse)
def admin_users_list(
    request: Request,
    search: Optional[str] = Query(None),
    role: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    success: Optional[str] = Query(None),
    service: AdminUserService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    items = service.list_users(search=search, role=role, status=status_filter)
    resp = templates.TemplateResponse(
        request=request,
        name="admin/users/list.html",
        context={
            "active_tab": "admin_users",
            "current_user": current_user,
            "users": items,
            "search": search or "",
            "selected_role": role or "",
            "selected_status": status_filter or "",
            "valid_roles": VALID_ROLES,
            "success_message": success,
        },
    )
    apply_no_cache_headers(resp)
    return resp


@router.get("/create", response_class=HTMLResponse)
def admin_users_create_form(
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    resp = templates.TemplateResponse(
        request=request,
        name="admin/users/create.html",
        context={
            "active_tab": "admin_users",
            "current_user": current_user,
            "valid_roles": VALID_ROLES,
            "form_data": {"username": "", "full_name": "", "roles": ["DSP"], "status": "ACTIVE"},
            "error_message": None,
        },
    )
    apply_no_cache_headers(resp)
    return resp


@router.post("/create", response_class=HTMLResponse)
def admin_users_create_submit(
    request: Request,
    username: str = Form(""),
    full_name: str = Form(""),
    roles: List[str] = Form(default=[]),
    status_val: str = Form("ACTIVE", alias="status"),
    initial_password: str = Form(""),
    service: AdminUserService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    form_data = {
        "username": username,
        "full_name": full_name,
        "roles": roles,
        "status": status_val,
    }
    try:
        req = AdminUserCreateRequest(
            username=username,
            full_name=full_name,
            roles=roles,
            status=status_val,
            initial_password=initial_password,
        )
        detail = service.create_user(req, actor_user_id=current_user.id)
        return RedirectResponse(
            url=f"/admin/users/{detail.id}?success=Tạo+tài+khoản+thành+công",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except ValidationError as exc:
        err_msg = "; ".join(e.get("msg", "Dữ liệu không hợp lệ") for e in exc.errors())
        status_code = status.HTTP_400_BAD_REQUEST
    except ConflictError as exc:
        err_msg = exc.message
        status_code = status.HTTP_409_CONFLICT
    except BusinessRuleViolationError as exc:
        err_msg = exc.message
        status_code = status.HTTP_400_BAD_REQUEST

    resp = templates.TemplateResponse(
        request=request,
        name="admin/users/create.html",
        context={
            "active_tab": "admin_users",
            "current_user": current_user,
            "valid_roles": VALID_ROLES,
            "form_data": form_data,
            "error_message": err_msg,
        },
        status_code=status_code,
    )
    apply_no_cache_headers(resp)
    return resp


@router.get("/{user_id}", response_class=HTMLResponse)
def admin_users_detail(
    request: Request,
    user_id: int,
    success: Optional[str] = Query(None),
    error: Optional[str] = Query(None),
    service: AdminUserService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    detail = service.get_user_detail(user_id)
    resp = templates.TemplateResponse(
        request=request,
        name="admin/users/detail.html",
        context={
            "active_tab": "admin_users",
            "current_user": current_user,
            "user_detail": detail,
            "valid_roles": VALID_ROLES,
            "success_message": success,
            "error_message": error,
        },
    )
    apply_no_cache_headers(resp)
    return resp


@router.post("/{user_id}/roles", response_class=HTMLResponse)
def admin_users_update_roles_submit(
    request: Request,
    user_id: int,
    roles: List[str] = Form(default=[]),
    reason: str = Form(""),
    expected_updated_at: Optional[str] = Form(None),
    service: AdminUserService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    try:
        req = AdminUserRolesUpdateRequest(
            roles=roles,
            reason=reason,
            expected_updated_at=expected_updated_at,
        )
        service.update_roles(user_id, req, actor_user_id=current_user.id)
        return RedirectResponse(
            url=f"/admin/users/{user_id}?success=Cập+nhật+vai+trò+thành+công",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except ValidationError as exc:
        err_msg = "; ".join(e.get("msg", "Dữ liệu không hợp lệ") for e in exc.errors())
        status_code = status.HTTP_400_BAD_REQUEST
    except ConflictError as exc:
        err_msg = exc.message
        status_code = status.HTTP_409_CONFLICT
    except BusinessRuleViolationError as exc:
        err_msg = exc.message
        status_code = status.HTTP_400_BAD_REQUEST

    detail = service.get_user_detail(user_id)
    resp = templates.TemplateResponse(
        request=request,
        name="admin/users/detail.html",
        context={
            "active_tab": "admin_users",
            "current_user": current_user,
            "user_detail": detail,
            "valid_roles": VALID_ROLES,
            "success_message": None,
            "error_message": err_msg,
        },
        status_code=status_code,
    )
    apply_no_cache_headers(resp)
    return resp


@router.post("/{user_id}/lock", response_class=HTMLResponse)
def admin_users_lock_submit(
    request: Request,
    user_id: int,
    reason: str = Form(""),
    expected_updated_at: Optional[str] = Form(None),
    service: AdminUserService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    try:
        req = AdminUserLockRequest(reason=reason, expected_updated_at=expected_updated_at)
        service.lock_user(user_id, req, actor_user_id=current_user.id)
        return RedirectResponse(
            url=f"/admin/users/{user_id}?success=Đã+khóa+tài+khoản",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except ValidationError as exc:
        err_msg = "; ".join(e.get("msg", "Dữ liệu không hợp lệ") for e in exc.errors())
        status_code = status.HTTP_400_BAD_REQUEST
    except ConflictError as exc:
        err_msg = exc.message
        status_code = status.HTTP_409_CONFLICT
    except BusinessRuleViolationError as exc:
        err_msg = exc.message
        status_code = status.HTTP_400_BAD_REQUEST

    detail = service.get_user_detail(user_id)
    resp = templates.TemplateResponse(
        request=request,
        name="admin/users/detail.html",
        context={
            "active_tab": "admin_users",
            "current_user": current_user,
            "user_detail": detail,
            "valid_roles": VALID_ROLES,
            "success_message": None,
            "error_message": err_msg,
        },
        status_code=status_code,
    )
    apply_no_cache_headers(resp)
    return resp


@router.post("/{user_id}/unlock", response_class=HTMLResponse)
def admin_users_unlock_submit(
    request: Request,
    user_id: int,
    reason: str = Form("Mở khóa tài khoản"),
    service: AdminUserService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    service.unlock_user(user_id, reason=reason, actor_user_id=current_user.id)
    return RedirectResponse(
        url=f"/admin/users/{user_id}?success=Đã+mở+khóa+tài+khoản",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/{user_id}/reset-password", response_class=HTMLResponse)
def admin_users_reset_password_submit(
    request: Request,
    user_id: int,
    new_password: str = Form(""),
    reason: str = Form(""),
    service: AdminUserService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    try:
        req = AdminUserResetPasswordRequest(new_password=new_password, reason=reason)
        service.reset_password(user_id, req, actor_user_id=current_user.id)
        return RedirectResponse(
            url=f"/admin/users/{user_id}?success=Đã+đặt+lại+mật+khẩu",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except ValidationError as exc:
        err_msg = "; ".join(e.get("msg", "Dữ liệu không hợp lệ") for e in exc.errors())
        status_code = status.HTTP_400_BAD_REQUEST
    except BusinessRuleViolationError as exc:
        err_msg = exc.message
        status_code = status.HTTP_400_BAD_REQUEST

    detail = service.get_user_detail(user_id)
    resp = templates.TemplateResponse(
        request=request,
        name="admin/users/detail.html",
        context={
            "active_tab": "admin_users",
            "current_user": current_user,
            "user_detail": detail,
            "valid_roles": VALID_ROLES,
            "success_message": None,
            "error_message": err_msg,
        },
        status_code=status_code,
    )
    apply_no_cache_headers(resp)
    return resp
