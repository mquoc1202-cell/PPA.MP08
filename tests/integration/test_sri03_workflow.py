from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.sri03_classification_service import SRI03ClassificationService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def test_sri03_ssr_workflow_classify_and_review(
    client: TestClient, db_session: Session, seed_test_users
):
    sal = seed_test_users["sal"]
    future_pickup = (datetime.now(HCM_TZ) + timedelta(hours=36)).strftime("%Y-%m-%dT%H:%M")
    req = ServiceRequestIntakeService(db_session).create_internal_request(
        {
            "service_type": "RENTAL",
            "customer_name": "Cty SSR SRI03",
            "contact_name": "Anh Bình",
            "phone": "0904555666",
            "desired_vehicle_type": "Xe 3.5T",
            "expected_start_time": future_pickup,
            "expected_end_time": (datetime.now(HCM_TZ) + timedelta(hours=72)).strftime("%Y-%m-%dT%H:%M"),
            "rental_purpose": "Thuê xe 3.5 tấn có tài chạy 3 ngày, xin báo giá",
        },
        actor_user_id=sal.id,
        actor_username=sal.username,
    )

    client.post("/login", data={"username": "sal_test", "password": "password123"}, follow_redirects=False)

    cls_post = client.post(f"/sales/requests/{req.request_code}/ai-classify", follow_redirects=True)
    assert cls_post.status_code == 200
    assert "Dịch vụ: RENTAL" in cls_post.text

    latest = SRI03ClassificationService(db_session).get_latest_for_request(req.request_code)
    assert latest is not None
    rev_post = client.post(
        f"/sales/requests/{req.request_code}/ai-classify/{latest.id}/review",
        data={"decision": "ACCEPTED", "version": str(latest.version)},
        follow_redirects=True,
    )
    assert rev_post.status_code == 200
    assert "ACCEPTED" in rev_post.text
