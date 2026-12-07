from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.sri04_extraction_service import SRI04ExtractionService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def test_sri04_ssr_workflow_extract_and_review(
    client: TestClient, db_session: Session, seed_test_users
):
    sal = seed_test_users["sal"]
    future_pickup = (datetime.now(HCM_TZ) + timedelta(hours=36)).strftime("%Y-%m-%dT%H:%M")
    req = ServiceRequestIntakeService(db_session).create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Cty SSR SRI04",
            "contact_name": "Anh Bình",
            "phone": "0904555666",
            "pickup_location": "Kho Bình Dương",
            "dropoff_location": "Cảng Cát Lái",
            "cargo_description": "Thùng hàng 2 tấn",
            "estimated_weight_kg": 2000,
            "expected_pickup_time": future_pickup,
            "notes": "Chở 2 tấn từ Kho Bình Dương đến Cảng Cát Lái lúc 10:00 ngày 09/12, liên hệ Anh Bình 0904555666",
        },
        actor_user_id=sal.id,
        actor_username=sal.username,
    )

    client.post("/login", data={"username": "sal_test", "password": "password123"}, follow_redirects=False)

    ext_post = client.post(f"/sales/requests/{req.request_code}/ai-extract", follow_redirects=True)
    assert ext_post.status_code == 200
    assert "0904555666" in ext_post.text
    assert "2000" in ext_post.text

    latest = SRI04ExtractionService(db_session).get_latest_for_request(req.request_code)
    assert latest is not None
    rev_post = client.post(
        f"/sales/requests/{req.request_code}/ai-extract/{latest.id}/review",
        data={
            "decision": "CONFIRMED",
            "version": str(latest.version),
            "field_orig__estimated_weight_kg": "2000",
            "field_val__estimated_weight_kg": "2100",
        },
        follow_redirects=True,
    )
    assert rev_post.status_code == 200
    assert "CORRECTED" in rev_post.text
