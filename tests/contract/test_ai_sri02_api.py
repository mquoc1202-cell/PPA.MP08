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


def test_ai_sri02_api_contract_rbac_and_metrics(
    client: TestClient, db_session: Session, seed_test_users
):
    sal = seed_test_users["sal"]
    future_pickup = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    intake = ServiceRequestIntakeService(db_session)
    r1 = intake.create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Cty API SRI02",
            "contact_name": "Anh Minh",
            "phone": "0909777888",
            "pickup_location": "Kho Q7",
            "dropoff_location": "Cảng Cát Lái",
            "cargo_description": "Thép cuộn",
            "estimated_weight_kg": 1500,
            "expected_pickup_time": future_pickup,
        },
        actor_user_id=sal.id,
        actor_username=sal.username,
    )
    r2 = intake.create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Cty API SRI02",
            "contact_name": "Anh Minh",
            "phone": "0909777888",
            "pickup_location": "Kho Q7",
            "dropoff_location": "Cảng Cát Lái",
            "cargo_description": "Thép cuộn",
            "estimated_weight_kg": 1500,
            "expected_pickup_time": future_pickup,
        },
        actor_user_id=sal.id,
        actor_username=sal.username,
    )

    # Unauthenticated -> 401
    assert client.post(f"/api/v1/ai/sri-02/requests/{r2.request_code}/check").status_code == 401

    # DSP -> 403
    _login(client, "dsp_test")
    assert client.post(f"/api/v1/ai/sri-02/requests/{r2.request_code}/check").status_code == 403

    # SAL -> 200 check + 200 decision
    _login(client, "sal_test")
    chk = client.post(f"/api/v1/ai/sri-02/requests/{r2.request_code}/check")
    assert chk.status_code == 200, chk.text
    cands = chk.json()["data"]["candidates"]
    assert len(cands) == 1
    assert cands[0]["candidate_request_code"] == r1.request_code

    dec = client.post(
        f"/api/v1/ai/sri-02/candidates/{cands[0]['id']}/decision",
        json={"decision": "LINKED_FOLLOWUP", "decision_note": "Đơn bổ sung", "version": cands[0]["version"]},
    )
    assert dec.status_code == 200
    assert dec.json()["data"]["decision_status"] == "LINKED_FOLLOWUP"

    # SAL cannot access metrics -> 403
    assert client.get("/api/v1/ai/sri-02/metrics").status_code == 403

    # MGR & ADM can access metrics -> 200
    for u in ("mgr_test", "adm_test"):
        _login(client, u)
        m = client.get("/api/v1/ai/sri-02/metrics")
        assert m.status_code == 200
        assert m.json()["data"]["linked_followup_count"] == 1
