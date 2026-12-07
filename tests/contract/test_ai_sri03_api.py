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


def test_ai_sri03_api_contract_and_rbac(
    client: TestClient, db_session: Session, seed_test_users
):
    sal = seed_test_users["sal"]
    future_pickup = (datetime.now(HCM_TZ) + timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M")
    req = ServiceRequestIntakeService(db_session).create_internal_request(
        {
            "service_type": "WAREHOUSE",
            "customer_name": "Cty API SRI03",
            "contact_name": "Anh Khoa",
            "phone": "0909666777",
            "cargo_description": "Hàng pallet",
            "expected_inbound_time": future_pickup,
            "expected_outbound_time": (datetime.now(HCM_TZ) + timedelta(hours=72)).strftime("%Y-%m-%dT%H:%M"),
            "lot_lines": [{"item_description": "Pallet hàng", "counting_unit": "PALLET", "quantity": 20}],
            "notes": "Cần lưu kho 20 pallet hàng và báo giá",
        },
        actor_user_id=sal.id,
        actor_username=sal.username,
    )

    assert client.post(f"/api/v1/ai/sri-03/requests/{req.request_code}/classify").status_code == 401

    _login(client, "dsp_test")
    assert client.post(f"/api/v1/ai/sri-03/requests/{req.request_code}/classify").status_code == 403

    _login(client, "sal_test")
    cls_resp = client.post(f"/api/v1/ai/sri-03/requests/{req.request_code}/classify")
    assert cls_resp.status_code == 200, cls_resp.text
    data = cls_resp.json()["data"]
    assert data["predicted_service_type"] == "WAREHOUSE"

    rev_resp = client.post(
        f"/api/v1/ai/sri-03/classifications/{data['id']}/review",
        json={"decision": "ACCEPTED", "review_note": "Đúng", "version": data["version"]},
    )
    assert rev_resp.status_code == 200
    assert rev_resp.json()["data"]["review_status"] == "ACCEPTED"

    assert client.get("/api/v1/ai/sri-03/metrics").status_code == 403

    for u in ("mgr_test", "adm_test"):
        _login(client, u)
        m = client.get("/api/v1/ai/sri-03/metrics")
        assert m.status_code == 200
        assert m.json()["data"]["accepted_count"] == 1
