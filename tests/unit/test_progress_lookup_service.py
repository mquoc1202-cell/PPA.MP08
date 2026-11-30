from datetime import datetime, timedelta, timezone
import logging

import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import RateLimitExceededError
from src.models.driver import Driver, DriverStatus
from src.models.lookup_attempt import LookupAttemptLog
from src.models.lookup_token import LookupTokenStatus, RequestLookupToken
from src.models.service_request import RequestSource, ServiceRequest, ServiceRequestStatus
from src.models.trip import Trip, TripStatus
from src.models.trip_event import TripEvent, TripEventType
from src.models.trip_issue import IssueStatus, TripIssue
from src.models.truck import Truck, TruckStatus
from src.services.lookup_token_service import LookupTokenService
from src.services.progress_lookup_service import (
    GENERIC_LOOKUP_FAILURE_MESSAGE,
    ProgressLookupService,
    PublicLookupFailedError,
    PublicLookupValidationError,
)
from src.services.service_request_service import ServiceRequestService


def _create_request_with_token(
    db_session: Session,
    *,
    sub_key: str,
    service_type: str = "FREIGHT",
    order_code: str | None = None,
    trip: Trip | None = None,
    status: str = ServiceRequestStatus.NEW.value,
) -> tuple[ServiceRequest, str]:
    svc = ServiceRequestService(db_session)
    now = datetime.now(timezone.utc)
    if service_type == "RENTAL":
        payload = {
            "service_type": "RENTAL",
            "customer_name": "Công ty Thuê Xe Kín",
            "contact_name": "Nguyễn Thị B",
            "phone": "0908111222",
            "email": "secret-rental@example.vn",
            "notes": "Ghi chú nội bộ khách hàng bí mật",
            "consent_accepted": True,
            "submission_key": sub_key,
            "desired_vehicle_type": "Xe tải 5T",
            "expected_start_time": (now + timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M"),
            "expected_end_time": (now + timedelta(hours=36)).strftime("%Y-%m-%dT%H:%M"),
            "rental_purpose": "Chuyển kho",
        }
    else:
        payload = {
            "service_type": "FREIGHT",
            "customer_name": "Khách Hàng Bí Mật 123",
            "contact_name": "Ông Trần Bí Mật",
            "phone": "0912345678",
            "email": "confidential-customer@example.vn",
            "notes": "INTERNAL_SECRET_CUSTOMER_NOTE",
            "consent_accepted": True,
            "submission_key": sub_key,
            "pickup_location": "Quận 7, TP.HCM",
            "dropoff_location": "Biên Hòa, Đồng Nai",
            "cargo_description": "Hàng điện tử",
            "estimated_weight_kg": 1000,
            "expected_pickup_time": (now + timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M"),
        }

    receipt = svc.submit_public_request(payload, client_ip="203.0.113.55")
    req = db_session.query(ServiceRequest).filter(ServiceRequest.request_code == receipt.request_code).one()
    if order_code or trip or status != ServiceRequestStatus.NEW.value:
        req.order_code = order_code
        req.linked_trip_id = trip.id if trip else None
        req.status = status
        db_session.commit()
        db_session.refresh(req)
    assert receipt.lookup_token is not None
    return req, receipt.lookup_token


def _create_sensitive_trip(db_session: Session) -> Trip:
    truck = Truck(
        plate_number="51C-777.88",
        normalized_plate="51C77788",
        truck_type="Xe tải kín 5T",
        capacity_kg=5000,
        status=TruckStatus.ACTIVE.value,
    )
    driver = Driver(
        driver_code="DRV-PRIVATE-01",
        full_name="Tài Xế Riêng Tư Nguyễn Văn X",
        phone_number="0988999000",
        status=DriverStatus.ACTIVE.value,
    )
    db_session.add_all([truck, driver])
    db_session.flush()

    now = datetime.now(timezone.utc)
    trip = Trip(
        reference_code="TRIP-PUB04-001",
        sender_name="Người Gửi Bí Mật",
        sender_phone="0977666555",
        pickup_address="123 Đường Nội Bộ",
        delivery_address="456 Kho Bí Mật",
        cargo_weight_kg=1000,
        cargo_type="Điện tử",
        status=TripStatus.IN_TRANSIT.value,
        assigned_truck_id=truck.id,
        assigned_driver_id=driver.id,
        recipient_name="Người Nhận Nội Bộ",
        delivery_notes="Ghi chú bàn giao nội bộ tuyệt mật",
        notes="Giá vốn 5,000,000 VND; công nợ 2,000,000 VND",
    )
    db_session.add(trip)
    db_session.flush()

    db_session.add_all([
        TripEvent(
            trip_id=trip.id,
            event_type=TripEventType.PICKUP_CONFIRMED.value,
            from_status=TripStatus.ASSIGNED.value,
            to_status=TripStatus.PICKED_UP.value,
            actual_time=now - timedelta(hours=3),
            recorded_at=now - timedelta(hours=3),
            notes="INTERNAL_PICKUP_EVENT_NOTE",
        ),
        TripEvent(
            trip_id=trip.id,
            event_type=TripEventType.DEPARTURE_CONFIRMED.value,
            from_status=TripStatus.PICKED_UP.value,
            to_status=TripStatus.IN_TRANSIT.value,
            actual_time=now - timedelta(hours=2),
            recorded_at=now - timedelta(hours=2),
            notes="INTERNAL_DEPART_EVENT_NOTE",
        ),
    ])
    db_session.add(
        TripIssue(
            trip_id=trip.id,
            issue_type="TRAFFIC_DELAY",
            description="INTERNAL_ISSUE_DESCRIPTION_DO_NOT_EXPOSE",
            handled_by="INTERNAL_STAFF_USERNAME_HANDLE",
            status=IssueStatus.OPEN.value,
            occurred_at=now - timedelta(hours=1),
        )
    )
    db_session.commit()
    db_session.refresh(trip)
    return trip


def test_lookup_by_request_and_linked_order_and_live_milestones(db_session: Session):
    """US1 & BR-05: Lookup works with both REQ- and linked ORD- using the same token, reflecting new events immediately."""
    # 1. Request without an order yet
    req_no_order, token_no_order = _create_request_with_token(db_session, sub_key="pl_unit_no_ord")
    service = ProgressLookupService(db_session)
    view_no_ord, matched_1 = service.lookup_progress(
        lookup_code=f" {req_no_order.request_code.lower()} ",
        lookup_token=token_no_order,
        client_ip="10.0.1.1",
    )
    assert matched_1 == "REQUEST_CODE"
    assert view_no_ord.request_code == req_no_order.request_code
    assert view_no_ord.has_order is False
    assert view_no_ord.order_code is None
    assert len(view_no_ord.milestones) == 1
    assert "(Asia/Ho_Chi_Minh)" in view_no_ord.milestones[0].occurred_at_display

    # 2. Request with linked 1-to-1 order & Trip
    trip = _create_sensitive_trip(db_session)
    req_with_ord, shared_token = _create_request_with_token(
        db_session,
        sub_key="pl_unit_with_ord",
        order_code="ORD-20261127-777",
        trip=trip,
        status=ServiceRequestStatus.CONFIRMED.value,
    )
    view_req, matched_req = service.lookup_progress(req_with_ord.request_code, shared_token, client_ip="10.0.1.2")
    view_ord, matched_ord = service.lookup_progress(" ord-20261127-777 ", shared_token, client_ip="10.0.1.2")
    assert matched_req == "REQUEST_CODE"
    assert matched_ord == "ORDER_CODE"
    assert view_req.order_code == "ORD-20261127-777"
    assert view_ord.request_code == req_with_ord.request_code
    assert view_ord.public_status == "DELAYED_OR_ISSUE"
    assert any(m.stage_code == "PICKED_UP" for m in view_ord.milestones)
    assert any(m.stage_code == "IN_TRANSIT" for m in view_ord.milestones)
    assert any(m.stage_code == "ISSUE_OPEN" for m in view_ord.milestones)

    # 3. Employee updates Trip with DELIVERY_CONFIRMED -> appears on immediate next lookup
    trip.status = TripStatus.DELIVERED.value
    for iss in trip.issues:
        iss.status = IssueStatus.RESOLVED.value
        iss.resolved_at = datetime.now(timezone.utc) - timedelta(minutes=20)
    db_session.add(
        TripEvent(
            trip_id=trip.id,
            event_type=TripEventType.DELIVERY_CONFIRMED.value,
            from_status=TripStatus.IN_TRANSIT.value,
            to_status=TripStatus.DELIVERED.value,
            actual_time=datetime.now(timezone.utc) - timedelta(minutes=10),
            recorded_at=datetime.now(timezone.utc) - timedelta(minutes=10),
        )
    )
    db_session.commit()

    view_updated, _ = service.lookup_progress("ORD-20261127-777", shared_token, client_ip="10.0.1.2")
    assert view_updated.public_status == "DELIVERED"
    assert any(m.stage_code == "DELIVERED" for m in view_updated.milestones)

    # 4. Non-freight RENTAL request with order_code and linked_trip_id=None still shows ORDER_CREATED
    rental_req, rental_tok = _create_request_with_token(
        db_session,
        sub_key="pl_unit_rental_ord",
        service_type="RENTAL",
        order_code="ORD-RENTAL-009",
        trip=None,
        status=ServiceRequestStatus.CONFIRMED.value,
    )
    rental_view, _ = service.lookup_progress(rental_req.order_code, rental_tok, client_ip="10.0.1.3")
    assert rental_view.has_order is True
    assert any(m.stage_code == "ORDER_CREATED" for m in rental_view.milestones)


def test_br18_strict_allowlist_and_anti_oracle_throttle_and_log_safety(
    db_session: Session, seed_test_users, caplog
):
    """US2 & US3: BR-18 excludes all internal/PII fields; 4 failure states identical; 10 fail/15m throttle; NFR-08 logs."""
    caplog.set_level(logging.DEBUG)
    trip = _create_sensitive_trip(db_session)
    req, valid_token = _create_request_with_token(
        db_session,
        sub_key="pl_unit_sec",
        order_code="ORD-SEC-001",
        trip=trip,
        status=ServiceRequestStatus.CONFIRMED.value,
    )
    service = ProgressLookupService(db_session)

    view, _ = service.lookup_progress(req.request_code, valid_token, client_ip="10.2.2.1")
    serialized = view.model_dump_json()

    forbidden_strings = [
        "203.0.113.55",
        "Khách Hàng Bí Mật 123",
        "Ông Trần Bí Mật",
        "0912345678",
        "confidential-customer@example.vn",
        "INTERNAL_SECRET_CUSTOMER_NOTE",
        "51C-777.88",
        "Tài Xế Riêng Tư Nguyễn Văn X",
        "0988999000",
        "0977666555",
        "Người Nhận Nội Bộ",
        "Ghi chú bàn giao nội bộ tuyệt mật",
        "Giá vốn 5,000,000 VND",
        "INTERNAL_PICKUP_EVENT_NOTE",
        "INTERNAL_DEPART_EVENT_NOTE",
        "INTERNAL_ISSUE_DESCRIPTION_DO_NOT_EXPOSE",
        "INTERNAL_STAFF_USERNAME_HANDLE",
        valid_token,
    ]
    for secret_val in forbidden_strings:
        assert secret_val not in serialized, f"Forbidden BR-18 value leaked: {secret_val}"

    # Verify all 4 failure modes raise the EXACT SAME message
    # 1) unknown code
    with pytest.raises(PublicLookupFailedError) as exc1:
        service.lookup_progress("REQ-NON-EXISTENT", valid_token, client_ip="10.2.2.2")
    # 2) wrong token
    with pytest.raises(PublicLookupFailedError) as exc2:
        service.lookup_progress(req.request_code, "Wrong-Token-Value-12345", client_ip="10.2.2.3")
    # 3) revoked token by SAL
    sal_user = seed_test_users["sal"]
    LookupTokenService(db_session).revoke_token_by_sal(
        req.request_code, sal_user.id, sal_user.username, "Thu hồi kiểm thử oracle"
    )
    with pytest.raises(PublicLookupFailedError) as exc3:
        service.lookup_progress(req.request_code, valid_token, client_ip="10.2.2.4")
    # 4) expired token
    req2, expired_tok = _create_request_with_token(db_session, sub_key="pl_unit_expired")
    tok_row2 = db_session.query(RequestLookupToken).filter(
        RequestLookupToken.service_request_id == req2.id
    ).one()
    tok_row2.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    db_session.commit()
    with pytest.raises(PublicLookupFailedError) as exc4:
        service.lookup_progress(req2.request_code, expired_tok, client_ip="10.2.2.5")

    assert exc1.value.message == GENERIC_LOOKUP_FAILURE_MESSAGE
    assert exc1.value.message == exc2.value.message == exc3.value.message == exc4.value.message

    # Empty / XSS inputs do not add rows to LookupAttemptLog
    before_attempts = db_session.query(LookupAttemptLog).count()
    with pytest.raises(PublicLookupValidationError):
        service.lookup_progress("", valid_token, client_ip="10.2.2.99")
    with pytest.raises(PublicLookupValidationError):
        service.lookup_progress("<script>alert(1)</script>", valid_token, client_ip="10.2.2.99")
    assert db_session.query(LookupAttemptLog).count() == before_attempts

    # 10 consecutive failures from same IP -> 11th blocked even with valid credentials
    req3, valid_tok3 = _create_request_with_token(db_session, sub_key="pl_unit_throttle")
    attacker_ip = "198.51.100.88"
    for _ in range(10):
        with pytest.raises(PublicLookupFailedError):
            service.lookup_progress(req3.request_code, "Bad-Token-Attempt-000", client_ip=attacker_ip)
    with pytest.raises(RateLimitExceededError):
        service.lookup_progress(req3.request_code, valid_tok3, client_ip=attacker_ip)

    # Another IP can still look up req3 cleanly
    ok_view, _ = service.lookup_progress(req3.request_code, valid_tok3, client_ip="198.51.100.89")
    assert ok_view.request_code == req3.request_code

    # NFR-08: Zero plaintext tokens or token hashes logged
    logs_text = "\n".join(rec.getMessage() for rec in caplog.records)
    assert valid_token not in logs_text
    assert valid_tok3 not in logs_text
    assert tok_row2.token_hash not in logs_text
