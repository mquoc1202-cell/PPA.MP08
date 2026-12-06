from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.services.sales_intake_service import ServiceRequestIntakeService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _login(client: TestClient, username: str):
    resp = client.post(
        "/login",
        data={"username": username, "password": "password123"},
        follow_redirects=False,
    )
    assert resp.status_code in (302, 303)


def test_ai_sri04_api_contract_and_rbac(
    client: TestClient, db_session: Session, seed_test_users
):
    sal = seed_test_users["sal"]
    future_pickup = (datetime.now(HCM_TZ) + timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M")
    req = ServiceRequestIntakeService(db_session).create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Cty API SRI04",
            "contact_name": "Anh Khoa",
            "phone": "0909666777",
            "pickup_location": "Kho Tân Bình",
            "dropoff_location": "Cảng Cát Lái",
            "cargo_description": "Hàng điện tử",
            "estimated_weight_kg": 1500,
            "expected_pickup_time": future_pickup,
        },
        actor_user_id=sal.id,
        actor_username=sal.username,
    )

    assert client.post(f"/api/v1/ai/sri-04/requests/{req.request_code}/extract").status_code == 401

    _login(client, "dsp_test")
    assert client.post(f"/api/v1/ai/sri-04/requests/{req.request_code}/extract").status_code == 403

    _login(client, "sal_test")
    ext_resp = client.post(
        f"/api/v1/ai/sri-04/requests/{req.request_code}/extract",
        json={"source_text": "Chở 1.5 tấn từ Kho Tân Bình đến Cảng Cát Lái lúc 08:30 ngày 05/12, SĐT 0909666777"},
    )
    assert ext_resp.status_code == 200, ext_resp.text
    data = ext_resp.json()["data"]
    assert len(data["fields"]) >= 3

    rev_resp = client.post(
        f"/api/v1/ai/sri-04/extractions/{data['id']}/review",
        json={"decision": "CONFIRMED", "field_updates": [], "review_note": "Chuẩn", "version": data["version"]},
    )
    assert rev_resp.status_code == 200
    assert rev_resp.json()["data"]["review_status"] == "CONFIRMED"

    assert client.get("/api/v1/ai/sri-04/metrics").status_code == 403

    for u in ("mgr_test", "adm_test"):
        _login(client, u)
        m = client.get("/api/v1/ai/sri-04/metrics")
        assert m.status_code == 200
        assert m.json()["data"]["total_extractions"] == 1
