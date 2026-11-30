import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError, ConflictError
from src.schemas.admin_user import (
    AdminUserCreateRequest,
    AdminUserLockRequest,
    AdminUserResetPasswordRequest,
    AdminUserRolesUpdateRequest,
)
from src.services.admin_user_service import AdminUserService
from src.services.auth_service import AuthService


def test_create_user_multi_role_duplicate_and_first_login_password_change(db_session: Session, seed_test_users):
    adm = seed_test_users["adm"]
    svc = AdminUserService(db_session)

    created = svc.create_user(
        AdminUserCreateRequest(
            username="  NewStaff_01  ",
            full_name="Nhân viên mới",
            roles=["SAL", "FIN"],
            status="ACTIVE",
            initial_password="InitPass123!",
        ),
        actor_user_id=adm.id,
    )
    assert created.username == "newstaff_01"
    assert created.roles == ["SAL", "FIN"]
    assert created.must_change_password is True
    assert len(created.audit_logs) == 1
    assert created.audit_logs[0].action == "ACCOUNT_CREATED"

    with pytest.raises(ConflictError):
        svc.create_user(
            AdminUserCreateRequest(
                username="NEWSTAFF_01",
                full_name="Trùng tên",
                roles=["SAL"],
                status="ACTIVE",
                initial_password="InitPass123!",
            ),
            actor_user_id=adm.id,
        )

    auth_svc = AuthService(db_session)
    login_res = auth_svc.login_with_session("newstaff_01", "InitPass123!")
    assert login_res.user.must_change_password is True
    assert login_res.user.roles == ["SAL", "FIN"]

    with pytest.raises(BusinessRuleViolationError):
        auth_svc.change_own_password(
            user_id=created.id,
            current_password="InitPass123!",
            new_password="InitPass123!",
            confirm_password="InitPass123!",
        )

    auth_svc.change_own_password(
        user_id=created.id,
        current_password="InitPass123!",
        new_password="NewStrongPass456!",
        confirm_password="NewStrongPass456!",
    )
    validated = auth_svc.validate_and_touch_session(login_res.session_token)
    assert validated.user is not None
    assert validated.user.must_change_password is False


def test_lock_unlock_reset_password_and_last_adm_guard(db_session: Session, seed_test_users):
    adm = seed_test_users["adm"]
    dsp = seed_test_users["dsp"]
    svc = AdminUserService(db_session)
    auth_svc = AuthService(db_session)

    # Cannot lock or remove ADM from the last active ADM
    with pytest.raises(ConflictError):
        svc.lock_user(adm.id, AdminUserLockRequest(reason="Thử khóa ADM cuối"), actor_user_id=adm.id)
    with pytest.raises(ConflictError):
        svc.update_roles(
            adm.id,
            AdminUserRolesUpdateRequest(roles=["MGR"], reason="Thử gỡ ADM cuối"),
            actor_user_id=adm.id,
        )

    # Existing DSP session is revoked immediately on lock
    dsp_login = auth_svc.login_with_session("dsp_test", "password123")
    svc.lock_user(dsp.id, AdminUserLockRequest(reason="Nghỉ việc"), actor_user_id=adm.id)
    assert auth_svc.validate_and_touch_session(dsp_login.session_token).user is None

    # Unlock restores access
    svc.unlock_user(dsp.id, reason="Quay lại làm việc", actor_user_id=adm.id)
    dsp_login2 = auth_svc.login_with_session("dsp_test", "password123")
    assert dsp_login2.user is not None

    # Reset password revokes session and forces must_change_password=True
    svc.reset_password(
        dsp.id,
        AdminUserResetPasswordRequest(new_password="ResetPass999!", reason="Quên mật khẩu"),
        actor_user_id=adm.id,
    )
    assert auth_svc.validate_and_touch_session(dsp_login2.session_token).user is None
    dsp_login3 = auth_svc.login_with_session("dsp_test", "ResetPass999!")
    assert dsp_login3.user.must_change_password is True
