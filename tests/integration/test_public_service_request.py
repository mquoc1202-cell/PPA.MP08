from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import re
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.seed import seed_public_contents
from src.models.service_request import RequestSource, ServiceRequest, ServiceRequestStatus

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _extract_submission_key(html: str) -> str:
    match = re.search(r'name="submission_key"\s+value="([^"]+)"', html)
    assert match is not None, "Missing hidden submission_key in form"
    return match.group(1)


def test_web_form_preselection_and_successful_submission(client: TestClient, db_session: Session):
    """US1 & US4: Guest submits valid FREIGHT form -> 303 /requests/confirmation -> shows receipt without URL code."""
    seed_public_contents(db_session)

    get_res = client.get("/requests/new?service=RENTAL")
    assert get_res.status_code == 200
    assert "POL-COM-001" in get_res.text
    assert 'value="RENTAL" selected' in get_res.text
    sub_key = _extract_submission_key(get_res.text)

    post_res = client.post(
        "/requests/new",
        data={
            "service_type": "RENTAL",
            "submission_key": sub_key,
            "customer_name": "Công ty Thương Mại Hòa Bình",
            "contact_name": "Chị Hoa",
            "phone": "+84912345678",
            "email": "hoa@hoabinh.vn",
            "notes": "Cần xe sạch sẽ",
            "desired_vehicle_type": "Xe tải thùng kín 5T",
            "expected_start_time": _future_iso(12),
            "expected_end_time": _future_iso(48),
            "rental_purpose": "Giao hàng siêu thị",
            "consent_accepted": "true",
        },
        follow_redirects=False,
    )
    assert post_res.status_code == 303
    assert post_res.headers["location"] == "/requests/confirmation"

    conf_res = client.get("/requests/confirmation", follow_redirects=False)
    assert conf_res.status_code == 200
    assert "no-store" in conf_res.headers.get("cache-control", "").lower()
    assert "REQ-" in conf_res.text
    assert "Asia/Ho_Chi_Minh" in conf_res.text
    assert "chưa phải xác nhận cung cấp dịch vụ, chưa giữ xe và chưa chốt báo giá" in conf_res.text
    assert "Công ty Thương Mại Hòa Bình" in conf_res.text

    req_row = db_session.query(ServiceRequest).first()
    assert req_row is not None
    assert req_row.status == ServiceRequestStatus.NEW.value
    assert req_row.source == RequestSource.WEBSITE.value


def test_web_form_preserves_inputs_on_validation_error(client: TestClient, db_session: Session):
    """US2: Missing required field / consent returns 400, highlights error, and preserves entered values."""
    seed_public_contents(db_session)
    sub_key = _extract_submission_key(client.get("/requests/new").text)

    res = client.post(
        "/requests/new",
        data={
            "service_type": "FREIGHT",
            "submission_key": sub_key,
            "customer_name": "Công ty Bảo Toàn Dữ Liệu",
            "contact_name": "Anh Nam",
            "phone": "123",
            "email": "nam@baotoan.vn",
            "pickup_location": "Cảng Cát Lái",
            "dropoff_location": "Biên Hòa",
            "freight_cargo_description": "Máy nén khí",
            "freight_estimated_weight_kg": "2000",
            "expected_pickup_time": _future_iso(24),
        },
        follow_redirects=False,
    )
    assert res.status_code == 400
    assert "Công ty Bảo Toàn Dữ Liệu" in res.text
    assert "Cảng Cát Lái" in res.text
    assert "nam@baotoan.vn" in res.text
    assert "Số điện thoại không hợp lệ" in res.text
    assert "xác nhận đã đọc thông tin sử dụng dữ liệu" in res.text
    assert db_session.query(ServiceRequest).count() == 0


def test_web_double_submit_idempotency_and_rate_limit_preserves_public_pages(client: TestClient, db_session: Session):
    """US3: Double-POST with same key creates 1 row; 6th POST -> 429 while GET / still returns 200."""
    seed_public_contents(db_session)

    # Repeat same submission_key twice
    same_key = _extract_submission_key(client.get("/requests/new").text)
    form_data = {
        "service_type": "FREIGHT",
        "submission_key": same_key,
        "customer_name": "Khách hàng Mạng Chậm",
        "contact_name": "Anh Hùng",
        "phone": "0912345678",
        "pickup_location": "Hà Nội",
        "dropoff_location": "Hải Phòng",
        "freight_cargo_description": "Hàng tiêu dùng",
        "freight_estimated_weight_kg": "1000",
        "expected_pickup_time": _future_iso(24),
        "consent_accepted": "true",
    }
    r1 = client.post("/requests/new", data=form_data, headers={"X-Forwarded-For": "198.51.100.22"}, follow_redirects=False)
    r2 = client.post("/requests/new", data=form_data, headers={"X-Forwarded-For": "198.51.100.22"}, follow_redirects=False)
    assert r1.status_code == 303
    assert r2.status_code == 303
    assert db_session.query(ServiceRequest).count() == 1

    # Submit 4 more distinct requests with same phone -> NO auto-customer merging, creates 4 more rows (total 5)
    for idx in range(2, 6):
        k = _extract_submission_key(client.get("/requests/new").text)
        assert k != same_key
        resp = client.post(
            "/requests/new",
            data={**form_data, "submission_key": k, "customer_name": f"Khách #{idx}"},
            headers={"X-Forwarded-For": "198.51.100.22"},
            follow_redirects=False,
        )
        assert resp.status_code == 303
    assert db_session.query(ServiceRequest).count() == 5

    # 6th distinct submission hits 429 rate limit
    k6 = _extract_submission_key(client.get("/requests/new").text)
    resp6 = client.post(
        "/requests/new",
        data={**form_data, "submission_key": k6, "customer_name": "Khách bị giới hạn"},
        headers={"X-Forwarded-For": "198.51.100.22"},
        follow_redirects=False,
    )
    assert resp6.status_code == 429
    assert "quá 5 yêu cầu trong 10 phút" in resp6.text
    assert "Khách bị giới hạn" in resp6.text
    assert db_session.query(ServiceRequest).count() == 5

    # Public info pages remain completely unblocked (NFR-03 / PUB-04 / NFR-12)
    assert client.get("/", headers={"X-Forwarded-For": "198.51.100.22"}).status_code == 200
    assert client.get("/services", headers={"X-Forwarded-For": "198.51.100.22"}).status_code == 200


def test_confirmation_redirects_without_session(client: TestClient, db_session: Session):
    """GET /requests/confirmation without prior session submission redirects safely to /requests/new."""
    seed_public_contents(db_session)
    res = client.get("/requests/confirmation", follow_redirects=False)
    assert res.status_code == 303
    assert res.headers["location"] == "/requests/new"
