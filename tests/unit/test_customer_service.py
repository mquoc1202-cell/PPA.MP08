from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError
from src.models.customer import Customer, CustomerStatus
from src.models.customer_audit import CustomerAuditAction
from src.models.service_request import ServiceRequest
from src.schemas.customer import CustomerCreateRequest, CustomerUpdateRequest
from src.services.customer_service import (
    ConcurrencyConflictError,
    CustomerService,
    DuplicateCustomerDetectedError,
)
from src.services.service_request_service import ServiceRequestService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def test_create_duplicate_anti_merge_and_optimistic_concurrency(db_session: Session, seed_test_users):
    """US1 & US2: CUS code BR-01, phone (0/+84) & email duplicate warning without auto-merge, separate reason, version lock."""
    sal = seed_test_users["sal"]
    svc = CustomerService(db_session)

    # 1. Create initial customer A
    cust_a = svc.create_customer(
        CustomerCreateRequest(
            customer_type="BUSINESS",
            name="Công ty Cổ phần Logistics Á Đông",
            contact_name="Trần Minh Tuấn",
            phone="0912-345-678",
            email="Contact@ADongLogistics.VN",
            address="Quận 7, TP.HCM",
        ),
        actor_user_id=sal.id,
        actor_username=sal.username,
    )
    assert cust_a.customer_code.startswith("CUS-")
    assert cust_a.phone_normalized == "0912345678"
    assert cust_a.email == "contact@adonglogistics.vn"
    assert cust_a.version == 1
    assert cust_a.status == CustomerStatus.ACTIVE.value

    # 2. Equivalent +84 phone triggers DuplicateCustomerDetectedError WITHOUT auto-merging or creating row
    with pytest.raises(DuplicateCustomerDetectedError) as dup_exc:
        svc.create_customer(
            CustomerCreateRequest(
                customer_type="BUSINESS",
                name="Chi nhánh Á Đông 2",
                contact_name="Nguyễn Lan",
                phone="+84 912 345 678",
            ),
            actor_user_id=sal.id,
            actor_username=sal.username,
        )
    assert len(dup_exc.value.duplicate_candidates) == 1
    assert dup_exc.value.duplicate_candidates[0].customer_code == cust_a.customer_code
    assert db_session.query(Customer).count() == 1

    # 3. Email match case-insensitive triggers duplicate; confirming override without reason raises BusinessRuleViolationError
    with pytest.raises(BusinessRuleViolationError):
        svc.create_customer(
            CustomerCreateRequest(
                customer_type="INDIVIDUAL",
                name="Cá nhân cùng email",
                contact_name="Lê Hùng",
                phone="0988777666",
                email="contact@adonglogistics.vn",
                confirm_separate_creation=True,
                separate_creation_reason="",
            ),
            actor_user_id=sal.id,
            actor_username=sal.username,
        )
    assert db_session.query(Customer).count() == 1

    # 4. Separate override with valid reason creates independent customer B + audit entry BR-17
    cust_b = svc.create_customer(
        CustomerCreateRequest(
            customer_type="BUSINESS",
            name="Công ty Con Á Đông Miền Nam",
            contact_name="Lê Hùng",
            phone="+84 912 345 678",
            confirm_separate_creation=True,
            separate_creation_reason="Công ty con dùng chung hotline tổng đài với công ty mẹ",
        ),
        actor_user_id=sal.id,
        actor_username=sal.username,
    )
    assert cust_b.customer_code != cust_a.customer_code
    assert db_session.query(Customer).count() == 2
    assert cust_b.audit_logs[0].action == CustomerAuditAction.CREATED_SEPARATE_OVERRIDE.value
    assert "tổng đài" in (cust_b.audit_logs[0].reason or "")

    # 5. Concurrent edit version lock: update succeeds v1 -> v2; stale v1 update rejected
    updated_a = svc.update_customer(
        cust_a.id,
        CustomerUpdateRequest(
            customer_type="BUSINESS",
            name="Công ty Cổ phần Logistics Á Đông (Mới)",
            contact_name="Trần Minh Tuấn",
            phone="0912345678",
            email="contact@adonglogistics.vn",
            address="Quận 1, TP.HCM",
            version=1,
        ),
        actor_user_id=sal.id,
        actor_username=sal.username,
    )
    assert updated_a.version == 2
    with pytest.raises(ConcurrencyConflictError):
        svc.update_customer(
            cust_a.id,
            CustomerUpdateRequest(
                customer_type="BUSINESS",
                name="Ghi đè phiên bản cũ",
                contact_name="Ai đó",
                phone="0912345678",
                version=1,
            ),
            actor_user_id=sal.id,
            actor_username=sal.username,
        )


def test_inactive_guard_history_preservation_and_order_snapshot_immutability(db_session: Session, seed_test_users):
    """US3 / BR-16: Editing customer never alters frozen OrderCustomerSnapshot or WEBSITE request; INACTIVE blocks new orders."""
    sal = seed_test_users["sal"]
    svc = CustomerService(db_session)

    cust = svc.create_customer(
        CustomerCreateRequest(
            customer_type="BUSINESS",
            name="Công ty Nguyên Thủy",
            contact_name="Chị Hoa Gốc",
            phone="0908111222",
            email="hoa@nguyenthuy.vn",
            address="Địa chỉ Gốc 123",
        ),
        actor_user_id=sal.id,
        actor_username=sal.username,
    )

    # Link a WEBSITE ServiceRequest + confirm a frozen OrderCustomerSnapshot
    receipt = ServiceRequestService(db_session).submit_public_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Tên khách gửi từ website ban đầu",
            "contact_name": "Liên hệ website",
            "phone": "0908111222",
            "consent_accepted": True,
            "submission_key": "sal01_unit_snap_req",
            "pickup_location": "HCM",
            "dropoff_location": "Đồng Nai",
            "cargo_description": "Hàng mẫu",
            "estimated_weight_kg": 600,
            "expected_pickup_time": _future_iso(24),
        },
        client_ip="10.0.2.1",
    )
    req_row = db_session.query(ServiceRequest).filter(ServiceRequest.request_code == receipt.request_code).one()
    req_row.customer_id = cust.id
    req_row.order_code = "ORD-SNAP-001"
    db_session.commit()

    snapshot = svc.create_order_snapshot_for_active_customer(
        customer_id=cust.id,
        order_code="ORD-SNAP-001",
        service_type="FREIGHT",
        service_request_id=req_row.id,
    )
    assert snapshot.snapshot_customer_name == "Công ty Nguyên Thủy"
    assert snapshot.snapshot_phone == "0908111222"

    # Update customer profile details -> snapshot and WEBSITE request remain unchanged!
    edited = svc.update_customer(
        cust.id,
        CustomerUpdateRequest(
            customer_type="BUSINESS",
            name="Công ty Đổi Tên Mới",
            contact_name="Anh Nam Mới",
            phone="0933444555",
            email="moi@doiten.vn",
            address="Địa chỉ Mới 999",
            version=cust.version,
        ),
        actor_user_id=sal.id,
        actor_username=sal.username,
    )
    db_session.refresh(snapshot)
    db_session.refresh(req_row)
    assert edited.name == "Công ty Đổi Tên Mới"
    assert snapshot.snapshot_customer_name == "Công ty Nguyên Thủy"
    assert snapshot.snapshot_contact_name == "Chị Hoa Gốc"
    assert snapshot.snapshot_phone == "0908111222"
    assert snapshot.snapshot_address == "Địa chỉ Gốc 123"
    assert req_row.customer_name == "Tên khách gửi từ website ban đầu"

    # Deactivate without reason -> BusinessRuleViolationError
    with pytest.raises(BusinessRuleViolationError):
        svc.change_status(cust.id, CustomerStatus.INACTIVE.value, "ab", actor_user_id=sal.id, actor_username=sal.username)

    # Deactivate with valid reason -> history stays, new order creation is blocked (FR-006)
    deactivated = svc.change_status(
        cust.id,
        CustomerStatus.INACTIVE.value,
        "Khách hàng tạm ngừng sử dụng dịch vụ",
        actor_user_id=sal.id,
        actor_username=sal.username,
    )
    assert deactivated.status == CustomerStatus.INACTIVE.value
    assert len(deactivated.related_requests) == 1
    assert len(deactivated.related_orders) == 1

    with pytest.raises(BusinessRuleViolationError):
        svc.create_order_snapshot_for_active_customer(
            customer_id=cust.id,
            order_code="ORD-BLOCKED-002",
            service_type="FREIGHT",
        )
