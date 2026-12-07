from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.services.sales_intake_service import ServiceRequestIntakeService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _login(client: TestClient, username: str, password: str = "password123"):
    resp = client.post(
        "/login",
        data={"username": username, "password": password},
        follow_redirects=False,
    )
    assert resp.status_code in (302, 303)


def test_ai_sri01_api_contract_and_rbac(
    client: TestClient, db_session: Session, seed_test_users
):
    sal = seed_test_users["sal"]
    future_pickup = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    req = ServiceRequestIntakeService(db_session).create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Cty API SRI01",
            "contact_name": "Anh Nam",
            "phone": "0909111333",
            "pickup_location": "Kho A",
            "dropoff_location": "Kho B",
            "cargo_description": "Hàng tiêu dùng",
            "estimated_weight_kg": 1000,
            "expected_pickup_time": future_pickup,
            "notes": "Giao 1.2 tấn lúc 9h ngày 6/12",
        },
        actor_user_id=sal.id,
        actor_username=sal.username,
    )

    # Unauthenticated -> 401
    unauth = client.post(f"/api/v1/ai/sri-01/requests/{req.request_code}/normalize")
    assert unauth.status_code == 401

    # DSP -> 403
    _login(client, "dsp_test")
    dsp_resp = client.post(f"/api/v1/ai/sri-01/requests/{req.request_code}/normalize")
    assert dsp_resp.status_code == 403

    # SAL -> 200 normalize + 200 review
    _login(client, "sal_test")
    norm_resp = client.post(
        f"/api/v1/ai/sri-01/requests/{req.request_code}/normalize",
        json={"source_text": "Giao 1.2 tấn lúc 9h ngày 6/12, sdt 0909 111 333"},
    )
    assert norm_resp.status_code == 200, norm_resp.text
    data = norm_resp.json()["data"]
    assert data["review_status"] == "PENDING_REVIEW"
    assert "1200 kg" in data["normalized_text"]

    rev_resp = client.post(
        f"/api/v1/ai/sri-01/normalizations/{data['id']}/review",
        json={"decision": "ACCEPTED", "review_note": "Chuẩn", "version": data["version"]},
    )
    assert rev_resp.status_code == 200, rev_resp.text
    assert rev_resp.json()["data"]["review_status"] == "ACCEPTED"

    # SAL cannot read AI logs -> 403
    sal_logs = client.get("/api/v1/ai/logs")
    assert sal_logs.status_code == 403

    # MGR & ADM can read AI logs -> 200
    for role_user in ("mgr_test", "adm_test"):
        _login(client, role_user)
        logs_resp = client.get(f"/api/v1/ai/logs?entity_code={req.request_code}")
        assert logs_resp.status_code == 200
        assert logs_resp.json()["data"]["total"] == 1
