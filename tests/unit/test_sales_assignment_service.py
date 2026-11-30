from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.core.security import hash_password
from src.core.seed import seed_public_contents
from src.models.service_request import ServiceRequestStatus
from src.models.user import User
from src.services.customer_service import ConcurrencyConflictError
from src.services.sales_assignment_service import SalesAssignmentService
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.service_request_service import ServiceRequestService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _past_iso(hours: int = 2) -> str:
    return (datetime.now(HCM_TZ) - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _seed_extra_sal_users(db: Session):
    pwd_hash = hash_password("password123")
    sal2 = User(username="sal2_unit", password_hash=pwd_hash, full_name="Nhân Viên SAL 2", role="SAL", is_active=True)
    sal_inactive = User(
        username="sal_off_unit",
        password_hash=pwd_hash,
        full_name="SAL Nghỉ Việc",
        role="SAL",
        is_active=False,
    )
    db.add_all([sal2, sal_inactive])
    db.flush()
    return sal2, sal_inactive


def _create_website_request(db: Session) -> str:
    pub = ServiceRequestService(db)
    receipt = pub.submit_public_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Công ty Giao Nhận Miền Đông",
            "contact_name": "Anh Hải",
            "phone": "0912345888",
            "consent_accepted": True,
            "submission_key": pub.generate_submission_key(),
            "pickup_location": "Thủ Đức, TP.HCM",
            "dropoff_location": "Vũng Tàu",
            "cargo_description": "Linh kiện cơ khí",
            "estimated_weight_kg": 1800,
            "expected_pickup_time": _future_iso(24),
        },
        client_ip="127.0.0.1",
    )
    return receipt.request_code


def test_assign_and_reassign_only_active_sal_with_br17_and_optimistic_lock(db_session: Session, seed_test_users):
    seed_public_contents(db_session)
    sal2, sal_inactive = _seed_extra_sal_users(db_session)
    req_code = _create_website_request(db_session)

    assign_svc = SalesAssignmentService(db_session)
    intake_svc = ServiceRequestIntakeService(db_session)

    # list_active_sal_assignees only returns ACTIVE users with role == SAL
    options = assign_svc.list_active_sal_assignees()
    usernames = {o.username for o in options}
    assert {"sal_test", "sal2_unit"} <= usernames
    assert "sal_off_unit" not in usernames
    assert "dsp_test" not in usernames
    assert "mgr_test" not in usernames
    assert "adm_test" not in usernames

    detail = intake_svc.get_request_detail(req_code)
    assert detail.assigned_user_id is None

    # Reject DSP, MGR, INACTIVE SAL, and missing user
    with pytest.raises(BusinessRuleViolationError, match="SAL"):
        assign_svc.assign_request(
            req_code,
            assignee_user_id=seed_test_users["dsp"].id,
            version=detail.version,
            reason=None,
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
        )
    with pytest.raises(BusinessRuleViolationError, match="SAL"):
        assign_svc.assign_request(
            req_code,
            assignee_user_id=seed_test_users["mgr"].id,
            version=detail.version,
            reason=None,
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
        )
    with pytest.raises(BusinessRuleViolationError, match="INACTIVE"):
        assign_svc.assign_request(
            req_code,
            assignee_user_id=sal_inactive.id,
            version=detail.version,
            reason=None,
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
        )
    with pytest.raises(EntityNotFoundError):
        assign_svc.assign_request(
            req_code,
            assignee_user_id=999999,
            version=detail.version,
            reason=None,
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
        )

    # Initial assignment to ACTIVE SAL succeeds (ASSIGNED)
    detail = assign_svc.assign_request(
        req_code,
        assignee_user_id=seed_test_users["sal"].id,
        version=detail.version,
        reason="Tiếp nhận xử lý khu vực HCM",
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    assert detail.assigned_username == "sal_test"
    assert len(detail.assignment_logs) == 1
    assert detail.assignment_logs[0].action == "ASSIGNED"
    assert detail.assignment_logs[0].new_assignee_username == "sal_test"

    # Assigning same person again is idempotent (no redundant audit entry)
    same_detail = assign_svc.assign_request(
        req_code,
        assignee_user_id=seed_test_users["sal"].id,
        version=detail.version,
        reason=None,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    assert len(same_detail.assignment_logs) == 1

    # Reassignment without reason is rejected
    with pytest.raises(BusinessRuleViolationError, match="lý do"):
        assign_svc.assign_request(
            req_code,
            assignee_user_id=sal2.id,
            version=detail.version,
            reason="  ",
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
        )

    # Concurrent stale version rejected with ConcurrencyConflictError
    with pytest.raises(ConcurrencyConflictError):
        assign_svc.assign_request(
            req_code,
            assignee_user_id=sal2.id,
            version=detail.version - 1,
            reason="Bàn giao ca chiều",
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
        )

    # Valid reassignment succeeds (REASSIGNED with previous -> new + reason)
    reassigned = assign_svc.assign_request(
        req_code,
        assignee_user_id=sal2.id,
        version=detail.version,
        reason="Chuyển chuyên viên phụ trách tuyến Vũng Tàu",
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    assert reassigned.assigned_username == "sal2_unit"
    assert len(reassigned.assignment_logs) == 2
    latest_log = reassigned.assignment_logs[0]
    assert latest_log.action == "REASSIGNED"
    assert latest_log.previous_assignee_username == "sal_test"
    assert latest_log.new_assignee_username == "sal2_unit"
    assert "tuyến Vũng Tàu" in (latest_log.reason or "")

    # Deactivating previous actor/assignee later does NOT erase historical audit usernames (BR-16)
    seed_test_users["sal"].is_active = False
    db_session.commit()
    db_session.expire_all()
    preserved = intake_svc.get_request_detail(req_code)
    assert preserved.assignment_logs[0].previous_assignee_username == "sal_test"

    # Closed requests block assignment changes
    seed_test_users["sal"].is_active = True
    db_session.commit()
    closed = intake_svc.transition_status(
        req_code,
        target_status=ServiceRequestStatus.CLOSED_LOST.value,
        reason="Khách hủy kế hoạch vận chuyển",
        version=preserved.version,
        actor_user_id=sal2.id,
        actor_username="sal2_unit",
    )
    with pytest.raises(BusinessRuleViolationError, match="CLOSED_LOST"):
        assign_svc.assign_request(
            req_code,
            assignee_user_id=seed_test_users["sal"].id,
            version=closed.version,
            reason="Thử mở lại",
            actor_user_id=sal2.id,
            actor_username="sal2_unit",
        )


def test_communication_logs_actual_time_validation_late_entry_and_immutable_amendments(
    db_session: Session, seed_test_users
):
    seed_public_contents(db_session)
    req_code = _create_website_request(db_session)
    other_code = _create_website_request(db_session)

    assign_svc = SalesAssignmentService(db_session)
    intake_svc = ServiceRequestIntakeService(db_session)

    # Future actual_contact_at MUST be rejected per SRS Section 5
    with pytest.raises(BusinessRuleViolationError, match="tương lai"):
        assign_svc.add_communication_log(
            req_code,
            contact_channel="PHONE",
            content="Gọi xác nhận trước lịch",
            actual_contact_at=_future_iso(2),
            next_action="Báo giá",
            next_follow_up_at=None,
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
        )

    # Late logging (past actual_contact_at) is permitted and stores actual vs system created_at separately
    past_time = _past_iso(3)
    item1 = assign_svc.add_communication_log(
        req_code,
        contact_channel="PHONE",
        content="<script>alert(1)</script>Khách hẹn lấy hàng tại kho số 2 vào sáng mai",
        actual_contact_at=past_time,
        next_action="Chuẩn bị bảng giá xe 5 tấn",
        next_follow_up_at=_future_iso(4),
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    assert "<script>" not in item1.content
    assert item1.entry_type == "COMMUNICATION"
    assert item1.actor_username == "sal_test"
    assert item1.next_action == "Chuẩn bị bảng giá xe 5 tấn"
    assert item1.actual_contact_at_display != item1.recorded_at_display

    # next_follow_up_at earlier than actual_contact_at rejected
    with pytest.raises(BusinessRuleViolationError, match="Thời hạn việc cần tiếp theo"):
        assign_svc.add_communication_log(
            req_code,
            contact_channel="EMAIL",
            content="Email xác nhận lại khối lượng",
            actual_contact_at=_past_iso(1),
            next_action="Kiểm tra",
            next_follow_up_at=_past_iso(5),
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
        )

    # Amendment must reference log in same request & preserve original log verbatim
    with pytest.raises(BusinessRuleViolationError, match="không thuộc yêu cầu"):
        assign_svc.add_communication_amendment(
            other_code,
            parent_log_id=item1.id,
            contact_channel="OTHER",
            content="Đính chính chéo yêu cầu",
            amendment_reason="Kiểm tra chặn chéo",
            actual_contact_at=None,
            next_action=None,
            next_follow_up_at=None,
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
        )

    amend = assign_svc.add_communication_amendment(
        req_code,
        parent_log_id=item1.id,
        contact_channel="PHONE",
        content="Đính chính: khách hẹn tại kho số 5 (không phải kho số 2)",
        amendment_reason="Nghe nhầm số kho khi ghi chú cuộc gọi",
        actual_contact_at=None,
        next_action="Cập nhật lại điểm lấy hàng",
        next_follow_up_at=None,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    assert amend.entry_type == "AMENDMENT"
    assert amend.parent_log_id == item1.id
    assert amend.amendment_reason == "Nghe nhầm số kho khi ghi chú cuộc gọi"

    detail = intake_svc.get_request_detail(req_code)
    assert len(detail.communication_logs) == 2
    assert detail.communication_logs[0].id == item1.id
    assert "kho số 2" in detail.communication_logs[0].content
    assert detail.communication_logs[1].id == amend.id
    assert detail.communication_logs[1].parent_log_id == item1.id
