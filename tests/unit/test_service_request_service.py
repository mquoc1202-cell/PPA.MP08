from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import RateLimitExceededError
from src.models.service_request import RequestSource, ServiceRequest, ServiceRequestStatus
from src.services.service_request_service import (
    ServiceRequestService,
    ServiceRequestValidationError,
)

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _base_freight_payload(submission_key: str = "sub_key_freight_001") -> dict:
    return {
        "service_type": "FREIGHT",
        "customer_name": "Công ty TNHH Minh Phát",
        "contact_name": "Nguyễn Văn Minh",
        "phone": "+84 912-345-678",
        "email": "minh@minhphat.vn",
        "notes": "Giao giờ hành chính",
        "consent_accepted": True,
        "submission_key": submission_key,
        "pickup_location": "Quận 7, TP.HCM",
        "dropoff_location": "KCN VSIP, Bình Dương",
        "cargo_description": "Linh kiện điện tử đóng thùng",
        "estimated_weight_kg": 1200,
        "expected_pickup_time": _future_iso(24),
        "estimated_volume": "8 m3",
        "preservation_notes": "Giữ khô ráo",
    }


def test_submit_freight_rental_and_warehouse_requests(db_session: Session):
    """BR-02 / BR-07 / BR-10: ServiceRequestService persists NEW WEBSITE requests for all 3 services."""
    service = ServiceRequestService(db_session)

    # 1. FREIGHT
    freight_receipt = service.submit_public_request(_base_freight_payload("sub_key_f1"), client_ip="10.0.0.1")
    assert freight_receipt.request_code.startswith("REQ-")
    assert freight_receipt.status == ServiceRequestStatus.NEW.value
    assert freight_receipt.phone_normalized == "+84912345678"

    # 2. RENTAL
    rental_receipt = service.submit_public_request(
        {
            "service_type": "RENTAL",
            "customer_name": "Công ty Xây Dựng An Phú",
            "contact_name": "Trần Thị Lan",
            "phone": "0908112233",
            "consent_accepted": True,
            "submission_key": "sub_key_r1",
            "desired_vehicle_type": "Xe tải thùng kín 5T",
            "expected_start_time": _future_iso(12),
            "expected_end_time": _future_iso(60),
            "rental_purpose": "Vận chuyển vật tư công trình",
        },
        client_ip="10.0.0.2",
    )
    assert rental_receipt.service_type == "RENTAL"

    # 3. WAREHOUSE with distinct counting units (BR-10: no cross-unit conversion)
    wh_receipt = service.submit_public_request(
        {
            "service_type": "WAREHOUSE",
            "customer_name": "Kho Hàng Nam Việt",
            "contact_name": "Lê Quang Huy",
            "phone": "0933445566",
            "consent_accepted": True,
            "submission_key": "sub_key_w1",
            "cargo_description": "Hàng tiêu dùng đóng gói",
            "expected_inbound_time": _future_iso(10),
            "expected_outbound_time": _future_iso(72),
            "estimated_weight_kg": 800,
            "lot_lines": [
                {"item_description": "Nước giải khát", "counting_unit": "THÙNG", "quantity": 25},
                {"item_description": "Mì gói", "counting_unit": "PALLET", "quantity": 4},
            ],
        },
        client_ip="10.0.0.3",
    )
    assert len(wh_receipt.lot_lines) == 2
    assert wh_receipt.lot_lines[0].counting_unit == "THÙNG"
    assert wh_receipt.lot_lines[0].quantity == 25
    assert wh_receipt.lot_lines[1].counting_unit == "PALLET"
    assert wh_receipt.lot_lines[1].quantity == 4

    rows = db_session.query(ServiceRequest).all()
    assert len(rows) == 3
    assert all(r.source == RequestSource.WEBSITE.value for r in rows)
    assert "client_ip" not in freight_receipt.model_dump()


def test_validation_rejects_missing_consent_bad_phone_past_time_and_bad_lots(db_session: Session):
    """FR-002/003/005/006: Invalid inputs raise ServiceRequestValidationError with per-field errors."""
    service = ServiceRequestService(db_session)
    payload = _base_freight_payload("sub_key_invalid_01")
    payload["consent_accepted"] = False
    payload["phone"] = "123"
    payload["email"] = "bad-email"
    payload["estimated_weight_kg"] = -5
    payload["expected_pickup_time"] = (datetime.now(HCM_TZ) - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M")

    with pytest.raises(ServiceRequestValidationError) as exc_info:
        service.submit_public_request(payload, client_ip="10.0.0.4")

    errs = exc_info.value.field_errors
    assert "consent_accepted" in errs
    assert "phone" in errs
    assert "email" in errs
    assert "estimated_weight_kg" in errs
    assert "expected_pickup_time" in errs
    assert db_session.query(ServiceRequest).count() == 0

    # RENTAL end <= start (BR-07)
    with pytest.raises(ServiceRequestValidationError) as rental_exc:
        service.submit_public_request(
            {
                "service_type": "RENTAL",
                "customer_name": "Test",
                "contact_name": "Tester",
                "phone": "0912345678",
                "consent_accepted": True,
                "submission_key": "sub_key_rental_bad",
                "desired_vehicle_type": "Xe 5T",
                "expected_start_time": _future_iso(48),
                "expected_end_time": _future_iso(24),
                "rental_purpose": "Test",
            },
            client_ip="10.0.0.4",
        )
    assert "expected_end_time" in rental_exc.value.field_errors

    # WAREHOUSE non-integer / zero lot quantity (BR-10)
    with pytest.raises(ServiceRequestValidationError) as wh_exc:
        service.submit_public_request(
            {
                "service_type": "WAREHOUSE",
                "customer_name": "Test",
                "contact_name": "Tester",
                "phone": "0912345678",
                "consent_accepted": True,
                "submission_key": "sub_key_wh_bad",
                "cargo_description": "Hàng test",
                "expected_inbound_time": _future_iso(10),
                "expected_outbound_time": _future_iso(20),
                "lot_lines": [{"counting_unit": "KIỆN", "quantity": 0}],
            },
            client_ip="10.0.0.4",
        )
    assert "lot_lines" in wh_exc.value.field_errors


def test_xss_neutralization_and_idempotency_and_rate_limit(db_session: Session):
    """NFR-12 & PUB-02 AC#3: Neutralize scripts, replay same submission_key, block 6th IP request."""
    service = ServiceRequestService(db_session)

    # 1. XSS stripped/neutralized
    xss_payload = _base_freight_payload("sub_key_xss_01")
    xss_payload["customer_name"] = "  <b>Công ty A</b><script>alert(1)</script>  "
    xss_payload["notes"] = '<img src=x onerror="evil()">Ghi chú sạch'
    receipt = service.submit_public_request(xss_payload, client_ip="192.168.1.50")
    assert "<script" not in receipt.customer_name.lower()
    assert "alert(1)" not in receipt.customer_name
    assert "<b>" not in receipt.customer_name
    assert "<img" not in (receipt.notes or "").lower()
    assert "Ghi chú sạch" in (receipt.notes or "")

    # 2. Idempotency replay returns same request_code and does not create duplicate row
    replay = service.submit_public_request(xss_payload, client_ip="192.168.1.50")
    assert replay.request_code == receipt.request_code
    assert replay.is_duplicate_submission is True
    assert db_session.query(ServiceRequest).count() == 1

    # 3. Submit 4 more distinct requests from same IP (total 5)
    for i in range(2, 6):
        p = _base_freight_payload(f"sub_key_rate_{i}")
        service.submit_public_request(p, client_ip="192.168.1.50")
    assert db_session.query(ServiceRequest).count() == 5

    # Replay of 5th submission_key still succeeds even at limit
    replay_5 = service.submit_public_request(_base_freight_payload("sub_key_rate_5"), client_ip="192.168.1.50")
    assert replay_5.is_duplicate_submission is True

    # 6th new submission within 10 minutes raises RateLimitExceededError
    with pytest.raises(RateLimitExceededError):
        service.submit_public_request(_base_freight_payload("sub_key_rate_6"), client_ip="192.168.1.50")
    assert db_session.query(ServiceRequest).count() == 5
