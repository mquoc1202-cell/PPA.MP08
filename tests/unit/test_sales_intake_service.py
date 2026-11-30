from datetime import datetime, timedelta
import hashlib
import logging
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError
from src.core.seed import seed_public_contents
from src.models.customer import CustomerStatus
from src.models.lookup_token import LookupTokenAuditLog, LookupTokenStatus, RequestLookupToken
from src.models.service_request import ServiceRequest, ServiceRequestStatus
from src.schemas.customer import CustomerCreateRequest
from src.services.customer_service import ConcurrencyConflictError, CustomerService
from src.services.lookup_token_service import LookupTokenService
from src.services.progress_lookup_service import PublicLookupFailedError, ProgressLookupService
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.service_request_service import ServiceRequestService, ServiceRequestValidationError

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _create_customer(db: Session, *, code_suffix: str, status: str = CustomerStatus.ACTIVE.value):
    svc = CustomerService(db)
    cust = svc.create_customer(
        CustomerCreateRequest(
            customer_type="BUSINESS",
            name=f"Khách Hàng {code_suffix}",
            contact_name="Nguyễn Văn Test",
            phone=f"0918{code_suffix.zfill(6)[:6]}",
            email=f"test{code_suffix}@example.com",
        ),
        actor_user_id=1,
        actor_username="sal_unit",
    )
    if status == CustomerStatus.INACTIVE.value:
        cust = svc.change_status(
            cust.id,
            CustomerStatus.INACTIVE.value,
            "Tạm ngưng kiểm thử",
            actor_user_id=1,
            actor_username="sal_unit",
        )
    return cust


def test_create_internal_requests_across_three_services_and_enforce_pub02_rules(db_session: Session, seed_test_users):
    seed_public_contents(db_session)
    intake = ServiceRequestIntakeService(db_session)
    active_cust = _create_customer(db_session, code_suffix="101001")

    freight = intake.create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Công ty Nội Bộ Freight",
            "contact_name": "Anh Bình",
            "phone": "+84 912 111 222",
            "customer_id": active_cust.id,
            "issue_lookup_token": True,
            "pickup_location": "Quận 7, TP.HCM",
            "dropoff_location": "Long An",
            "cargo_description": "Hàng điện tử",
            "estimated_weight_kg": 1200,
            "expected_pickup_time": _future_iso(24),
        },
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    assert freight.source == "INTERNAL"
    assert freight.status == "NEW"
    assert freight.attached_customer_code == active_cust.customer_code
    assert freight.issued_lookup_token is not None
    assert freight.active_token_status == "ACTIVE"

    rental = intake.create_internal_request(
        {
            "service_type": "RENTAL",
            "customer_name": "Công ty Thuê Xe Nội Bộ",
            "contact_name": "Chị Hoa",
            "phone": "0903111222",
            "issue_lookup_token": False,
            "desired_vehicle_type": "Xe tải 5 tấn",
            "expected_start_time": _future_iso(24),
            "expected_end_time": _future_iso(48),
            "rental_purpose": "Chuyển kho thiết bị",
        },
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    assert rental.service_type == "RENTAL"
    assert rental.issued_lookup_token is None
    assert rental.active_token_status == "NONE"

    warehouse = intake.create_internal_request(
        {
            "service_type": "WAREHOUSE",
            "customer_name": "Công ty Kho Nội Bộ",
            "contact_name": "Anh Khoa",
            "phone": "0988777666",
            "cargo_description": "Bao bì thực phẩm",
            "expected_inbound_time": _future_iso(12),
            "expected_outbound_time": _future_iso(72),
            "lot_lines": [{"item_description": "Thùng carton", "counting_unit": "KIỆN", "quantity": 40}],
        },
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    assert warehouse.service_type == "WAREHOUSE"
    assert len(warehouse.lot_lines) == 1

    # BR-10: Invalid weight <= 0 fails with same validation rules as PUB-02
    with pytest.raises(ServiceRequestValidationError):
        intake.create_internal_request(
            {
                "service_type": "FREIGHT",
                "customer_name": "Sai tải trọng",
                "contact_name": "Test",
                "phone": "0912345000",
                "pickup_location": "HCM",
                "dropoff_location": "HN",
                "cargo_description": "Thép",
                "estimated_weight_kg": 0,
                "expected_pickup_time": _future_iso(24),
            },
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
        )


def test_website_immutability_clarifications_customer_attachment_and_srs41_transitions(
    db_session: Session, seed_test_users
):
    seed_public_contents(db_session)
    pub_service = ServiceRequestService(db_session)
    intake = ServiceRequestIntakeService(db_session)

    # Create a WEBSITE submission missing dropoff completeness? No, PUB-02 validates required fields,
    # then suppose customer adjusts dropoff via clarification while original WEBSITE details stay intact.
    created_pub = pub_service.submit_public_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Khách Website Gốc",
            "contact_name": "Cô Lan",
            "phone": "0905123456",
            "email": "lan@webgoc.vn",
            "notes": "Ghi chú gốc từ web",
            "consent_accepted": True,
            "submission_key": pub_service.generate_submission_key(),
            "pickup_location": "Cảng Cát Lái",
            "dropoff_location": "Chưa rõ cổng nhận",
            "cargo_description": "Máy nén khí",
            "estimated_weight_kg": 800,
            "expected_pickup_time": _future_iso(24),
        },
        client_ip="127.0.0.1",
    )
    code = created_pub.request_code
    detail = intake.get_request_detail(code)
    assert detail.status == "NEW"

    # Cannot jump directly NEW -> QUOTING
    with pytest.raises(BusinessRuleViolationError):
        intake.transition_status(
            code,
            target_status="QUOTING",
            reason=None,
            version=detail.version,
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
        )

    # NEW -> CLARIFYING
    detail = intake.transition_status(
        code,
        target_status="CLARIFYING",
        reason=None,
        version=detail.version,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    assert detail.status == "CLARIFYING"

    # Cannot transition CLARIFYING -> QUOTING without attached ACTIVE customer
    with pytest.raises(BusinessRuleViolationError, match="ACTIVE"):
        intake.transition_status(
            code,
            target_status="QUOTING",
            reason=None,
            version=detail.version,
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
        )

    # Reject INACTIVE customer attachment
    inactive_cust = _create_customer(db_session, code_suffix="102002", status=CustomerStatus.INACTIVE.value)
    with pytest.raises(BusinessRuleViolationError, match="INACTIVE"):
        intake.attach_customer(
            code,
            customer_id=inactive_cust.id,
            version=detail.version,
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
        )

    # Attach ACTIVE customer
    active_cust = _create_customer(db_session, code_suffix="103003")
    detail = intake.attach_customer(
        code,
        customer_id=active_cust.id,
        version=detail.version,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    assert detail.attached_customer_code == active_cust.customer_code

    # Add clarification updating dropoff_location -> original_service_details MUST remain unchanged!
    detail = intake.add_clarification(
        code,
        contact_channel="PHONE",
        summary="Xác nhận giao tại Cổng B KCN Amata Đồng Nai",
        supplemental_details={"dropoff_location": "Cổng B KCN Amata, Đồng Nai"},
        version=detail.version,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    assert detail.original_service_details["dropoff_location"] == "Chưa rõ cổng nhận"
    assert detail.effective_service_details["dropoff_location"] == "Cổng B KCN Amata, Đồng Nai"
    assert detail.customer_name == "Khách Website Gốc"
    assert detail.notes == "Ghi chú gốc từ web"
    assert len(detail.clarifications) == 1

    # Now CLARIFYING -> QUOTING succeeds, and QUOTING -> CLARIFYING is allowed
    detail = intake.transition_status(
        code,
        target_status="QUOTING",
        reason=None,
        version=detail.version,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    assert detail.status == "QUOTING"

    detail = intake.transition_status(
        code,
        target_status="CLARIFYING",
        reason=None,
        version=detail.version,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    assert detail.status == "CLARIFYING"

    # Stale optimistic lock version rejected
    with pytest.raises(ConcurrencyConflictError):
        intake.transition_status(
            code,
            target_status="CLOSED_LOST",
            reason="Khách hủy kế hoạch",
            version=detail.version - 1,
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
        )

    # CLOSED_LOST requires reason >= 3 chars, keeps DB row intact (BR-16)
    with pytest.raises(BusinessRuleViolationError, match="lý do"):
        intake.transition_status(
            code,
            target_status="CLOSED_LOST",
            reason="",
            version=detail.version,
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
        )

    closed = intake.transition_status(
        code,
        target_status="CLOSED_LOST",
        reason="Khách tạm hoãn giao nhận sang quý sau",
        version=detail.version,
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    assert closed.status == "CLOSED_LOST"
    assert closed.closed_reason == "Khách tạm hoãn giao nhận sang quý sau"

    # Closed terminal state cannot transition again; CONFIRMED is also immutable
    with pytest.raises(BusinessRuleViolationError):
        intake.transition_status(
            code,
            target_status="CLARIFYING",
            reason=None,
            version=closed.version,
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
        )

    row = db_session.query(ServiceRequest).filter(ServiceRequest.request_code == code).first()
    assert row is not None
    row.status = ServiceRequestStatus.CONFIRMED.value
    db_session.commit()
    db_session.expire_all()
    with pytest.raises(BusinessRuleViolationError):
        intake.transition_status(
            code,
            target_status="CLOSED_LOST",
            reason="Thử đóng đơn đã confirmed",
            version=row.version,
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
        )


def test_verified_token_reissuance_revokes_old_and_never_logs_secrets(
    db_session: Session, seed_test_users, caplog
):
    caplog.set_level(logging.DEBUG)
    seed_public_contents(db_session)
    pub_service = ServiceRequestService(db_session)
    intake = ServiceRequestIntakeService(db_session)
    tok_service = LookupTokenService(db_session)

    created_pub = pub_service.submit_public_request(
        {
            "service_type": "RENTAL",
            "customer_name": "Công ty Bảo Mật Token",
            "contact_name": "Anh Minh",
            "phone": "0913000999",
            "consent_accepted": True,
            "submission_key": pub_service.generate_submission_key(),
            "desired_vehicle_type": "Xe 3.5 tấn",
            "expected_start_time": _future_iso(24),
            "expected_end_time": _future_iso(48),
            "rental_purpose": "Chạy nội thành",
        },
        client_ip="127.0.0.1",
    )
    old_token = created_pub.lookup_token
    assert old_token is not None

    with pytest.raises(BusinessRuleViolationError):
        intake.reissue_token_with_verification(
            created_pub.request_code,
            verification_method="a",
            reason="Lý do hợp lệ",
            actor_user_id=seed_test_users["sal"].id,
            actor_username="sal_test",
        )

    reissued = intake.reissue_token_with_verification(
        created_pub.request_code,
        verification_method="Gọi điện SĐT 0913000999 xác nhận tên Anh Minh",
        reason="Khách làm mất link tra cứu ban đầu",
        actor_user_id=seed_test_users["sal"].id,
        actor_username="sal_test",
    )
    new_token = reissued.issued_lookup_token
    assert new_token and new_token != old_token

    # Old token invalidated immediately; new token resolves via ProgressLookupService
    progress_svc = ProgressLookupService(db_session)
    with pytest.raises(PublicLookupFailedError):
        progress_svc.lookup_progress(
            lookup_code=created_pub.request_code,
            lookup_token=old_token,
            client_ip="127.0.0.1",
        )
    view, _ = progress_svc.lookup_progress(
        lookup_code=created_pub.request_code,
        lookup_token=new_token,
        client_ip="127.0.0.1",
    )
    assert view.request_code == created_pub.request_code

    pub_row = db_session.query(ServiceRequest).filter(ServiceRequest.request_code == created_pub.request_code).first()
    assert pub_row is not None
    tokens = (
        db_session.query(RequestLookupToken)
        .filter(RequestLookupToken.service_request_id == pub_row.id)
        .all()
    )
    revoked_rows = [t for t in tokens if t.status == LookupTokenStatus.REVOKED.value]
    active_rows = [t for t in tokens if t.status == LookupTokenStatus.ACTIVE.value]
    assert len(revoked_rows) == 1
    assert len(active_rows) == 1

    tok_audit = (
        db_session.query(LookupTokenAuditLog)
        .filter(LookupTokenAuditLog.service_request_id == pub_row.id)
        .order_by(LookupTokenAuditLog.id.desc())
        .first()
    )
    assert tok_audit is not None
    assert tok_audit.verification_method == "Gọi điện SĐT 0913000999 xác nhận tên Anh Minh"

    old_hash = hashlib.sha256(old_token.encode("utf-8")).hexdigest()
    new_hash = hashlib.sha256(new_token.encode("utf-8")).hexdigest()
    assert old_token not in caplog.text
    assert new_token not in caplog.text
    assert old_hash not in caplog.text
    assert new_hash not in caplog.text
