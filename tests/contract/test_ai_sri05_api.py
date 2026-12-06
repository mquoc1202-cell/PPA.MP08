from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.config import settings
from src.services.sales_intake_service import ServiceRequestIntakeService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _login(client: TestClient, username: str):
    resp = client.post(
        "/login",
        data={"username": username, "password": "password123"},
        follow_redirects=False,
    )
    assert resp.status_code in (302, 303)


def test_ai_sri05_api_contract_and_rbac(
    client: TestClient, db_session: Session, seed_test_users, monkeypatch
):
    sal = seed_test_users["sal"]
    future_pickup = (datetime.now(HCM_TZ) + timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M")
    req = ServiceRequestIntakeService(db_session).create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Cty API SRI05",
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
    import json
    from src.models.service_request import ServiceRequest
    sr_row = db_session.query(ServiceRequest).filter(ServiceRequest.request_code == req.request_code).first()
    details = json.loads(sr_row.service_details_json)
    details.pop("dropoff_location", None)
    sr_row.service_details_json = json.dumps(details, ensure_ascii=False)
    db_session.commit()

    # Unauthenticated -> 401
    assert client.post(f"/api/v1/ai/sri-05/requests/{req.request_code}/generate").status_code == 401

    # Non-SAL -> 403
    _login(client, "dsp_test")
    assert client.post(f"/api/v1/ai/sri-05/requests/{req.request_code}/generate").status_code == 403

    # SAL generates draft
    _login(client, "sal_test")
    gen_resp = client.post(f"/api/v1/ai/sri-05/requests/{req.request_code}/generate")
    assert gen_resp.status_code == 200
    body = gen_resp.json()
    assert body["success"] is True
    draft_id = body["data"]["draft_id"]
    assert "dropoff_location" in body["data"]["missing_fields"]
    assert body["data"]["handover_summary"]["reference_code"] == req.request_code

    # SAL cannot access metrics -> 403
    assert client.get("/api/v1/ai/sri-05/metrics").status_code == 403

    # SAL reviews with EDITED + rating=5
    rev_resp = client.post(
        f"/api/v1/ai/sri-05/drafts/{draft_id}/review",
        json={
            "action": "EDITED",
            "final_questions": ["Anh Khoa vui lòng bổ sung địa chỉ giao hàng?"],
            "final_handover_summary": "Tóm tắt bàn giao đã duyệt",
            "usefulness_rating": 5,
            "version": 1,
        },
    )
    assert rev_resp.status_code == 200
    assert rev_resp.json()["data"]["version"] == 2
    assert rev_resp.json()["data"]["usefulness_rating"] == 5

    # Stale version -> 409
    stale_resp = client.post(
        f"/api/v1/ai/sri-05/drafts/{draft_id}/review",
        json={"action": "ACCEPTED", "version": 1},
    )
    assert stale_resp.status_code == 409

    # MGR reads metrics -> 200
    _login(client, "mgr_test")
    m_resp = client.get("/api/v1/ai/sri-05/metrics")
    assert m_resp.status_code == 200
    m_data = m_resp.json()["data"]
    assert m_data["total_drafts"] >= 1
    assert m_data["edited_count"] >= 1
    assert m_data["avg_usefulness_rating"] == 5.0

    # Kill switch disabled -> clean error
    _login(client, "sal_test")
    monkeypatch.setattr(settings, "SRI05_ENABLED", False)
    off_resp = client.post(f"/api/v1/ai/sri-05/requests/{req.request_code}/generate")
    assert off_resp.status_code in (400, 422, 503)
