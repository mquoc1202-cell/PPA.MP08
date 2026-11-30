from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.admin_user import (
    AdminUserCreateRequest,
    AdminUserDetailResponse,
    AdminUserListResponse,
    AdminUserLockRequest,
    AdminUserResetPasswordRequest,
    AdminUserRolesUpdateRequest,
    AdminUserUnlockRequest,
)
from src.schemas.auth import UserSession
from src.services.admin_user_service import AdminUserService

router = APIRouter(prefix="/admin/users", tags=["Admin Users (ADM-02)"])


def _get_service(db: Session = Depends(get_db)) -> AdminUserService:
    return AdminUserService(db)


@router.get("", response_model=AdminUserListResponse)
def list_admin_users(
    search: Optional[str] = Query(None, description="Tìm theo tên đăng nhập hoặc tên hiển thị"),
    role: Optional[str] = Query(None, description="Lọc theo vai trò"),
    status_filter: Optional[str] = Query(None, alias="status", description="Lọc theo trạng thái (ACTIVE/LOCKED)"),
    service: AdminUserService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    items = service.list_users(search=search, role=role, status=status_filter)
    return AdminUserListResponse(success=True, data=items, meta={"total": len(items)})


@router.post("", response_model=AdminUserDetailResponse, status_code=status.HTTP_201_CREATED)
def create_admin_user(
    req: AdminUserCreateRequest,
    service: AdminUserService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    detail = service.create_user(req, actor_user_id=current_user.id)
    return AdminUserDetailResponse(success=True, data=detail)


@router.get("/{user_id}", response_model=AdminUserDetailResponse)
def get_admin_user_detail(
    user_id: int,
    service: AdminUserService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    detail = service.get_user_detail(user_id)
    return AdminUserDetailResponse(success=True, data=detail)


@router.put("/{user_id}/roles", response_model=AdminUserDetailResponse)
def update_admin_user_roles(
    user_id: int,
    req: AdminUserRolesUpdateRequest,
    service: AdminUserService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    detail = service.update_roles(user_id, req, actor_user_id=current_user.id)
    return AdminUserDetailResponse(success=True, data=detail)


@router.post("/{user_id}/lock", response_model=AdminUserDetailResponse)
def lock_admin_user(
    user_id: int,
    req: AdminUserLockRequest,
    service: AdminUserService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    detail = service.lock_user(user_id, req, actor_user_id=current_user.id)
    return AdminUserDetailResponse(success=True, data=detail)


@router.post("/{user_id}/unlock", response_model=AdminUserDetailResponse)
def unlock_admin_user(
    user_id: int,
    req: AdminUserUnlockRequest = AdminUserUnlockRequest(),
    service: AdminUserService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    detail = service.unlock_user(user_id, reason=req.reason or "Mở khóa tài khoản", actor_user_id=current_user.id)
    return AdminUserDetailResponse(success=True, data=detail)


@router.post("/{user_id}/reset-password", response_model=AdminUserDetailResponse)
def reset_admin_user_password(
    user_id: int,
    req: AdminUserResetPasswordRequest,
    service: AdminUserService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    detail = service.reset_password(user_id, req, actor_user_id=current_user.id)
    return AdminUserDetailResponse(success=True, data=detail)
