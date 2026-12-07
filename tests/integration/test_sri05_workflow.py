from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.models.ai_interaction_log import AIInteractionLog
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.sri05_clarification_service import SRI05ClarificationService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def test_sri05_ssr_workflow_generate_and_review(
    client: TestClient, db_session: Session, seed_test_users
):
    sal = seed_test_users["sal"]
    future_pickup = (datetime.now(HCM_TZ) + timedelta(hours=36)).strftime("%Y-%m-%dT%H:%M")
    req = ServiceRequestIntakeService(db_session).create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Cty SSR SRI05",
            "contact_name": "Anh Bình",
            "phone": "0904555666",
            "pickup_location": "Kho Bình Dương",
            "dropoff_location": "Cảng Cát Lái",
            "cargo_description": "Thùng hàng 2 tấn",
            "estimated_weight_kg": 2000,
            "expected_pickup_time": future_pickup,
            "notes": "Chở 2 tấn từ Kho Bình Dương, liên hệ Anh Bình 0904555666",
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

    client.post(
        "/login",
        data={"username": "sal_test", "password": "password123"},
        follow_redirects=False,
    )

    gen_post = client.post(
        f"/sales/requests/{req.request_code}/ai-clarify",
        follow_redirects=True,
    )
    assert gen_post.status_code == 200
    assert "AI SRI-05" in gen_post.text
    assert req.request_code in gen_post.text

    latest = SRI05ClarificationService(db_session).get_latest_by_request_code(req.request_code)
    assert latest is not None
    assert "dropoff_location" in latest.missing_fields

    rev_post = client.post(
        f"/sales/requests/{req.request_code}/ai-clarify/{latest.draft_id}/review",
        data={
            "version": str(latest.version),
            "action": "EDITED",
            "usefulness_rating": "5",
            "final_questions_text": "Anh Bình vui lòng cho biết địa chỉ giao hàng cụ thể?",
            "final_handover_summary": "Tóm tắt bàn giao đã rà soát",
            "review_note": "Rất hữu ích",
        },
        follow_redirects=True,
    )
    assert rev_post.status_code == 200
    assert "EDITED" in rev_post.text
    assert "5/5" in rev_post.text

    log = (
        db_session.query(AIInteractionLog)
        .filter(AIInteractionLog.id == latest.ai_interaction_id)
        .first()
    )
    assert log is not None and log.feedback_status == "EDITED"
