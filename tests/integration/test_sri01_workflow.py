from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.services.sales_intake_service import ServiceRequestIntakeService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def test_sri01_ssr_workflow_normalize_and_review(
    client: TestClient, db_session: Session, seed_test_users
):
    sal = seed_test_users["sal"]
    future_pickup = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    req = ServiceRequestIntakeService(db_session).create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Cty SSR SRI01",
            "contact_name": "Chị Hoa",
            "phone": "0908777666",
            "pickup_location": "Kho Cát Lái",
            "dropoff_location": "Biên Hòa",
            "cargo_description": "Bao bì giấy",
            "estimated_weight_kg": 2500,
            "expected_pickup_time": future_pickup,
            "notes": "can giao 2.5tan luc 14h30 ngay 8/12",
        },
        actor_user_id=sal.id,
        actor_username=sal.username,
    )

    login_resp = client.post(
        "/login",
        data={"username": "sal_test", "password": "password123"},
        follow_redirects=False,
    )
    assert login_resp.status_code in (302, 303)

    # Trigger SSR normalize
    norm_post = client.post(
        f"/sales/requests/{req.request_code}/ai-normalize",
        follow_redirects=True,
    )
    assert norm_post.status_code == 200
    assert "2500 kg" in norm_post.text
    assert "14:30" in norm_post.text
    assert "NỘI DUNG GỐC (KHÔNG ĐỔI)" in norm_post.text

    # Trigger SSR review (ACCEPTED)
    from src.services.sri01_normalization_service import SRI01NormalizationService

    latest = SRI01NormalizationService(db_session).get_latest_for_request(req.request_code)
    assert latest is not None
    rev_post = client.post(
        f"/sales/requests/{req.request_code}/ai-normalize/{latest.id}/review",
        data={"decision": "ACCEPTED", "review_note": "OK SSR", "version": str(latest.version)},
        follow_redirects=True,
    )
    assert rev_post.status_code == 200
    assert "ACCEPTED" in rev_post.text
