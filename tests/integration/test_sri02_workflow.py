from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.sri02_duplicate_service import SRI02DuplicateService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def test_sri02_ssr_workflow_check_and_decision(
    client: TestClient, db_session: Session, seed_test_users
):
    sal = seed_test_users["sal"]
    future_pickup = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    intake = ServiceRequestIntakeService(db_session)
    r1 = intake.create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Cty SSR SRI02",
            "contact_name": "Chị Mai",
            "phone": "0903444555",
            "pickup_location": "Kho Bình Chánh",
            "dropoff_location": "Long An",
            "cargo_description": "Hàng nông sản",
            "estimated_weight_kg": 1800,
            "expected_pickup_time": future_pickup,
        },
        actor_user_id=sal.id,
        actor_username=sal.username,
    )
    r2 = intake.create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Cty SSR SRI02",
            "contact_name": "Chị Mai",
            "phone": "0903444555",
            "pickup_location": "Kho Bình Chánh",
            "dropoff_location": "Long An",
            "cargo_description": "Hàng nông sản",
            "estimated_weight_kg": 1800,
            "expected_pickup_time": future_pickup,
        },
        actor_user_id=sal.id,
        actor_username=sal.username,
    )

    client.post("/login", data={"username": "sal_test", "password": "password123"}, follow_redirects=False)

    chk = client.post(f"/sales/requests/{r2.request_code}/ai-duplicates", follow_redirects=True)
    assert chk.status_code == 200
    assert r1.request_code in chk.text
    assert "Trùng số điện thoại liên hệ" in chk.text

    cands = SRI02DuplicateService(db_session).get_latest_candidates(r2.request_code)
    assert len(cands) == 1
    dec = client.post(
        f"/sales/requests/{r2.request_code}/ai-duplicates/{cands[0].id}/decision",
        data={"decision": "NOT_DUPLICATE", "version": str(cands[0].version)},
        follow_redirects=True,
    )
    assert dec.status_code == 200
    assert "NOT_DUPLICATE" in dec.text
