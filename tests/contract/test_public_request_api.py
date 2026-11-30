from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.models.booking import ResourceBooking
from src.models.service_request import RequestSource, ServiceRequest, ServiceRequestStatus
from src.models.trip import Trip
from src.models.truck import Truck
from src.models.user import User

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def test_public_request_api_contract_lifecycle(client: TestClient, db_session: Session):
    """POST /api/v1/public/requests creates NEW WEBSITE request, supports idempotency, enforces 429."""
    payload = {
        "service_type": "WAREHOUSE",
        "customer_name": "Công ty Cổ phần Logistics Miền Nam",
        "contact_name": "Phạm Minh Tuấn",
        "phone": "0912345678",
        "email": "tuan@mnlogistics.vn",
        "notes": "Cần lưu kho 3 ngày",
        "consent_accepted": True,
        "submission_key": "api_sub_key_wh_001",
        "cargo_description": "Thiết bị gia dụng",
        "expected_inbound_time": _future_iso(12),
        "expected_outbound_time": _future_iso(84),
        "estimated_weight_kg": 950,
        "lot_lines": [
            {"item_description": "Thùng carton lớn", "counting_unit": "THÙNG", "quantity": 15},
            {"item_description": "Kiện gỗ", "counting_unit": "PALLET", "quantity": 2},
        ],
    }

    res1 = client.post("/api/v1/public/requests", json=payload, headers={"X-Forwarded-For": "203.0.113.10"})
    assert res1.status_code == 201
    body1 = res1.json()
    assert body1["success"] is True
    assert body1["data"]["status"] == ServiceRequestStatus.NEW.value
    assert body1["data"]["request_code"].startswith("REQ-")
    assert len(body1["data"]["lot_lines"]) == 2
    assert "client_ip" not in body1["data"]

    # Zero side effects on internal operational tables
    assert db_session.query(User).count() == 0
    assert db_session.query(Truck).count() == 0
    assert db_session.query(ResourceBooking).count() == 0
    assert db_session.query(Trip).count() == 0

    # Idempotent retry returns 200 and same request_code
    res2 = client.post("/api/v1/public/requests", json=payload, headers={"X-Forwarded-For": "203.0.113.10"})
    assert res2.status_code == 200
    assert res2.json()["data"]["request_code"] == body1["data"]["request_code"]
    assert res2.json()["meta"]["duplicate"] is True
    assert db_session.query(ServiceRequest).count() == 1
    assert db_session.query(ServiceRequest).first().source == RequestSource.WEBSITE.value

    # 4 more distinct requests -> 201; 6th -> 429
    for idx in range(2, 6):
        r = client.post(
            "/api/v1/public/requests",
            json={
                "service_type": "FREIGHT",
                "customer_name": f"Khách hàng {idx}",
                "contact_name": "Liên hệ",
                "phone": "0912345678",
                "consent_accepted": True,
                "submission_key": f"api_sub_key_f_{idx}",
                "pickup_location": "HCM",
                "dropoff_location": "Long An",
                "cargo_description": "Hàng mẫu",
                "estimated_weight_kg": 500,
                "expected_pickup_time": _future_iso(12),
            },
            headers={"X-Forwarded-For": "203.0.113.10"},
        )
        assert r.status_code == 201

    res6 = client.post(
        "/api/v1/public/requests",
        json={
            "service_type": "FREIGHT",
            "customer_name": "Khách hàng 6",
            "contact_name": "Liên hệ",
            "phone": "0912345678",
            "consent_accepted": True,
            "submission_key": "api_sub_key_f_6",
            "pickup_location": "HCM",
            "dropoff_location": "Long An",
            "cargo_description": "Hàng mẫu",
            "estimated_weight_kg": 500,
            "expected_pickup_time": _future_iso(12),
        },
        headers={"X-Forwarded-For": "203.0.113.10"},
    )
    assert res6.status_code == 429
    assert "Retry-After" in res6.headers
    assert db_session.query(ServiceRequest).count() == 5


def test_public_request_api_validation_error(client: TestClient, db_session: Session):
    """Invalid payload or missing consent returns HTTP 400 and creates zero rows."""
    res = client.post(
        "/api/v1/public/requests",
        json={
            "service_type": "RENTAL",
            "customer_name": "Công ty B",
            "contact_name": "Anh B",
            "phone": "0912345678",
            "consent_accepted": False,
            "submission_key": "api_sub_key_bad_01",
            "desired_vehicle_type": "Xe 5T",
            "expected_start_time": _future_iso(10),
            "expected_end_time": _future_iso(30),
            "rental_purpose": "Chuyển kho",
        },
    )
    assert res.status_code == 400
    assert res.json()["success"] is False
    assert db_session.query(ServiceRequest).count() == 0
