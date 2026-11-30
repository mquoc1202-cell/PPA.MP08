import json
from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy.orm import Session

from src.core.exceptions import (
    BusinessRuleViolationError,
    ConflictError,
    EntityNotFoundError,
)
from src.core.logging import get_logger
from src.core.security import hash_password
from src.models.account_audit_log import AccountAuditAction
from src.models.user import User, UserRole
from src.repositories.account_audit_repo import AccountAuditRepository
from src.repositories.auth_session_repo import AuthSessionRepository
from src.repositories.user_repo import UserRepository
from src.schemas.admin_user import (
    AccountAuditLogItem,
    AdminUserCreateRequest,
    AdminUserDetailPayload,
    AdminUserItem,
    AdminUserLockRequest,
    AdminUserResetPasswordRequest,
    AdminUserRolesUpdateRequest,
)

logger = get_logger("admin_user_service")


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AdminUserService:
    """Service orchestrating ADM-02 account lifecycle, multi-role RBAC, last-ADM guard, and BR-17 audit."""

    def __init__(self, db: Session):
        self.db = db
        self.user_repo = UserRepository(db)
        self.session_repo = AuthSessionRepository(db)
        self.audit_repo = AccountAuditRepository(db)

    def _to_item(self, user: User, roles: List[str]) -> AdminUserItem:
        return AdminUserItem(
            id=user.id,
            username=user.username,
            full_name=user.full_name,
            primary_role=user.role,
            roles=roles,
            status="ACTIVE" if user.is_active else "LOCKED",
            is_active=bool(user.is_active),
            must_change_password=bool(getattr(user, "must_change_password", False)),
            created_at=user.created_at,
            updated_at=user.updated_at,
        )

    def _check_optimistic_lock(self, user: User, expected_updated_at: Optional[str]) -> None:
        if not expected_updated_at:
            return
        actual = user.updated_at.isoformat() if user.updated_at else ""
        if expected_updated_at.strip() != actual:
            raise ConflictError(
                "Hồ sơ tài khoản vừa được quản trị viên khác cập nhật. Vui lòng tải lại trang trước khi lưu."
            )

    def _ensure_not_last_active_adm(self, user: User, new_roles: Optional[List[str]] = None, new_is_active: Optional[bool] = None) -> None:
        current_roles = self.user_repo.get_roles_for_user(user)
        was_active_adm = bool(user.is_active) and (UserRole.ADM.value in current_roles)
        if not was_active_adm:
            return
        will_be_active = user.is_active if new_is_active is None else new_is_active
        will_have_adm = (UserRole.ADM.value in current_roles) if new_roles is None else (UserRole.ADM.value in new_roles)
        if will_be_active and will_have_adm:
            return
        other_active_adm = self.user_repo.count_active_users_with_role(
            UserRole.ADM.value,
            exclude_user_id=user.id,
        )
        if other_active_adm < 1:
            raise ConflictError(
                "Không thể khóa hoặc gỡ quyền ADM của tài khoản quản trị hoạt động cuối cùng."
            )

    def list_users(
        self,
        *,
        search: Optional[str] = None,
        role: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[AdminUserItem]:
        users = self.user_repo.list_filtered(search=search, role=role, status=status)
        roles_map = self.user_repo.get_roles_map_for_users(users)
        return [self._to_item(u, roles_map.get(u.id, [u.role])) for u in users]

    def get_user_detail(self, user_id: int) -> AdminUserDetailPayload:
        user = self.user_repo.get_by_id(user_id)
        if not user:
            raise EntityNotFoundError(f"Không tìm thấy tài khoản ID {user_id}.")
        roles = self.user_repo.get_roles_for_user(user)
        logs = self.audit_repo.list_for_user(user.id)
        actor_ids = {l.actor_user_id for l in logs if l.actor_user_id is not None}
        actor_map = {}
        for aid in actor_ids:
            actor = self.user_repo.get_by_id(aid)
            if actor:
                actor_map[aid] = actor.username

        audit_items = [
            AccountAuditLogItem(
                id=l.id,
                action=l.action,
                actor_username=actor_map.get(l.actor_user_id) if l.actor_user_id else None,
                before_value=l.before_value,
                after_value=l.after_value,
                reason=l.reason,
                created_at=l.created_at,
            )
            for l in logs
        ]
        item = self._to_item(user, roles)
        return AdminUserDetailPayload(**item.model_dump(), audit_logs=audit_items)

    def create_user(self, req: AdminUserCreateRequest, *, actor_user_id: int) -> AdminUserDetailPayload:
        existing = self.user_repo.get_by_normalized_username(req.username)
        if existing:
            raise ConflictError(f"Tên đăng nhập '{req.username}' đã tồn tại trong hệ thống.")

        is_active = req.status == "ACTIVE"
        user = User(
            username=req.username.strip().lower(),
            password_hash=hash_password(req.initial_password),
            full_name=req.full_name,
            role=req.roles[0],
            is_active=is_active,
            must_change_password=True,
            session_version=1,
        )
        self.db.add(user)
        self.db.flush()

        self.user_repo.set_roles_for_user(user, req.roles, assigned_by_user_id=actor_user_id)
        self.audit_repo.add_log(
            target_user_id=user.id,
            actor_user_id=actor_user_id,
            action=AccountAuditAction.ACCOUNT_CREATED.value,
            before_value=None,
            after_value=json.dumps({"roles": req.roles, "status": req.status, "must_change_password": True}),
            reason="Khởi tạo tài khoản nội bộ",
        )
        self.db.commit()
        self.db.refresh(user)
        logger.info("Admin %s created user '%s' with roles=%s status=%s", actor_user_id, user.username, req.roles, req.status)
        return self.get_user_detail(user.id)

    def update_roles(
        self,
        user_id: int,
        req: AdminUserRolesUpdateRequest,
        *,
        actor_user_id: int,
    ) -> AdminUserDetailPayload:
        user = self.user_repo.get_by_id(user_id)
        if not user:
            raise EntityNotFoundError(f"Không tìm thấy tài khoản ID {user_id}.")

        self._check_optimistic_lock(user, req.expected_updated_at)
        self._ensure_not_last_active_adm(user, new_roles=req.roles)

        before_roles = self.user_repo.get_roles_for_user(user)
        if before_roles == req.roles:
            return self.get_user_detail(user.id)

        self.user_repo.set_roles_for_user(user, req.roles, assigned_by_user_id=actor_user_id)
        user.updated_at = _utcnow_naive()
        self.db.add(user)
        self.audit_repo.add_log(
            target_user_id=user.id,
            actor_user_id=actor_user_id,
            action=AccountAuditAction.ROLES_UPDATED.value,
            before_value=json.dumps({"roles": before_roles}),
            after_value=json.dumps({"roles": req.roles}),
            reason=req.reason,
        )
        self.db.commit()
        logger.info("Admin %s updated roles for '%s': %s -> %s", actor_user_id, user.username, before_roles, req.roles)
        return self.get_user_detail(user.id)

    def lock_user(
        self,
        user_id: int,
        req: AdminUserLockRequest,
        *,
        actor_user_id: int,
    ) -> AdminUserDetailPayload:
        user = self.user_repo.get_by_id(user_id)
        if not user:
            raise EntityNotFoundError(f"Không tìm thấy tài khoản ID {user_id}.")

        self._check_optimistic_lock(user, req.expected_updated_at)
        self._ensure_not_last_active_adm(user, new_is_active=False)

        if not user.is_active:
            raise BusinessRuleViolationError("Tài khoản này đã ở trạng thái khóa.")

        now = _utcnow_naive()
        user.is_active = False
        user.session_version = (user.session_version or 1) + 1
        user.updated_at = now
        self.db.add(user)
        self.session_repo.revoke_all_for_user(user.id, now=now, reason="ACCOUNT_LOCKED_BY_ADM")
        self.audit_repo.add_log(
            target_user_id=user.id,
            actor_user_id=actor_user_id,
            action=AccountAuditAction.ACCOUNT_LOCKED.value,
            before_value=json.dumps({"status": "ACTIVE"}),
            after_value=json.dumps({"status": "LOCKED"}),
            reason=req.reason,
        )
        self.db.commit()
        logger.info("Admin %s locked user '%s' and revoked all sessions.", actor_user_id, user.username)
        return self.get_user_detail(user.id)

    def unlock_user(
        self,
        user_id: int,
        *,
        reason: str,
        actor_user_id: int,
    ) -> AdminUserDetailPayload:
        user = self.user_repo.get_by_id(user_id)
        if not user:
            raise EntityNotFoundError(f"Không tìm thấy tài khoản ID {user_id}.")

        now = _utcnow_naive()
        was_active = bool(user.is_active)
        user.is_active = True
        user.failed_login_count = 0
        user.failed_window_started_at = None
        user.locked_until = None
        user.updated_at = now
        self.db.add(user)
        self.audit_repo.add_log(
            target_user_id=user.id,
            actor_user_id=actor_user_id,
            action=AccountAuditAction.ACCOUNT_UNLOCKED.value,
            before_value=json.dumps({"status": "ACTIVE" if was_active else "LOCKED"}),
            after_value=json.dumps({"status": "ACTIVE"}),
            reason=reason or "Mở khóa tài khoản",
        )
        self.db.commit()
        logger.info("Admin %s unlocked user '%s'.", actor_user_id, user.username)
        return self.get_user_detail(user.id)

    def reset_password(
        self,
        user_id: int,
        req: AdminUserResetPasswordRequest,
        *,
        actor_user_id: int,
    ) -> AdminUserDetailPayload:
        user = self.user_repo.get_by_id(user_id)
        if not user:
            raise EntityNotFoundError(f"Không tìm thấy tài khoản ID {user_id}.")

        now = _utcnow_naive()
        user.password_hash = hash_password(req.new_password)
        user.must_change_password = True
        user.session_version = (user.session_version or 1) + 1
        user.failed_login_count = 0
        user.failed_window_started_at = None
        user.locked_until = None
        user.updated_at = now
        self.db.add(user)
        self.session_repo.revoke_all_for_user(user.id, now=now, reason="PASSWORD_RESET_BY_ADM")
        self.audit_repo.add_log(
            target_user_id=user.id,
            actor_user_id=actor_user_id,
            action=AccountAuditAction.PASSWORD_RESET.value,
            before_value="password_hash=***",
            after_value="must_change_password=true",
            reason=req.reason,
        )
        self.db.commit()
        logger.info("Admin %s reset password for user '%s' and revoked all sessions.", actor_user_id, user.username)
        return self.get_user_detail(user.id)
