from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.exceptions import (
    BusinessRuleViolationError,
    ConflictError,
    PermissionDeniedError,
)
from src.models.ai_interaction_log import AIInteractionLog
from src.schemas.ai_sri04 import FieldReviewUpdate
from src.schemas.ai_sri05 import ClarificationReviewInput
from src.services.ai_gateway import AIGateway, AIGatewayResult
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.sri04_extraction_service import SRI04ExtractionService
from src.services.sri05_clarification_service import (
    REQUIRED_FIELDS_BY_SERVICE,
    SRI05ClarificationService,
)

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


class _MockCommitmentGateway(AIGateway):
    """Simulates a model returning an unfounded price/vehicle commitment."""

    def run_structured(self, *, use_case_code, system_instruction, user_data, response_schema, fallback_fn):
        return AIGatewayResult(
            output_data={
                "questions": [
                    {
                        "field_name": "dropoff_location",
                        "question": "Giá là 5 triệu và chắc chắn có xe giao ngay, anh gửi địa chỉ giao nhé?",
                        "reason": "Thiếu điểm giao",
                    }
                ],
                "need_summary": "Cam kết có xe 2 tấn giá là 5 triệu",
            },
            model_name="gemini-2.5-flash",
            used_fallback=False,
            status="SUCCESS",
            latency_ms=42,
        )


def test_sri05_50_cases_missing_field_coverage_and_no_repeat():
    """
    Acceptance criteria (01_AI_Requirements.pdf):
    - >= 50 cases: >= 95% missing required fields covered
    - 100% confirmed fields NOT repeated
    - 100% questions/summaries contain NO unfounded price/schedule commitment
    """
    cases = []
    services = ["FREIGHT", "RENTAL", "WAREHOUSE"]
    for i in range(54):
        svc = services[i % 3]
        spec = REQUIRED_FIELDS_BY_SERVICE[svc]
        known = {}
        expected_missing = []
        for idx, (fname, _, _) in enumerate(spec):
            if (i + idx) % 2 == 0:
                known[fname] = f"val_{fname}_{i}"
            else:
                expected_missing.append(fname)
        cases.append((f"REQ-TEST-{i:03d}", svc, known, expected_missing))

    covered_cases = 0
    for req_code, svc, known, expected_missing in cases:
        missing, questions, summary = SRI05ClarificationService.deterministic_generate(
            request_code=req_code,
            service_type=svc,
            known_fields=known,
            conflicts=[],
            deadline="05/12/2026 09:00",
        )
        asked_fields = {q.field_name for q in questions}
        # Must cover all missing required fields
        if set(expected_missing).issubset(asked_fields) and set(missing) == set(expected_missing):
            covered_cases += 1
        # Must NEVER re-ask already known/confirmed fields
        assert asked_fields.isdisjoint(set(known.keys()))
        # Must NEVER contain unfounded commitment
        for q in questions:
            assert not SRI05ClarificationService.contains_unfounded_commitment(q.question)
        assert not SRI05ClarificationService.contains_unfounded_commitment(summary.formatted_text)
        # 5-part handover summary completeness
        assert req_code in summary.formatted_text
        assert summary.need_summary
        assert summary.reference_code == req_code

    coverage_ratio = covered_cases / len(cases)
    assert coverage_ratio >= 0.95, f"Coverage {coverage_ratio:.2f} < 0.95"


def test_sri05_sri04_confirmed_fields_and_commitment_sanitizer(
    db_session: Session, seed_test_users
):
    sal = seed_test_users["sal"]
    future_pickup = (datetime.now(HCM_TZ) + timedelta(hours=36)).strftime("%Y-%m-%dT%H:%M")
    req = ServiceRequestIntakeService(db_session).create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Cty Test SRI05",
            "contact_name": "Anh Minh",
            "phone": "0909123456",
            "pickup_location": "Kho Tân Bình",
            "dropoff_location": "Cảng Cát Lái",
            "cargo_description": "Hàng điện máy",
            "estimated_weight_kg": 1500,
            "expected_pickup_time": future_pickup,
            "notes": "Chở 1.5 tấn từ Kho Tân Bình, SĐT 0909123456",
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

    # Confirm SRI-04 extraction first
    ext = SRI04ExtractionService(db_session).extract_request(
        req.request_code,
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    SRI04ExtractionService(db_session).review_extraction(
        ext.id,
        decision="CONFIRMED",
        field_updates=[FieldReviewUpdate(field_name="phone", value="0909123456", status="CONFIRMED")],
        review_note="OK",
        version=ext.version,
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )

    svc = SRI05ClarificationService(db_session, gateway=_MockCommitmentGateway())
    draft = svc.generate_clarification(
        request_code=req.request_code,
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    assert draft.provider_source == "GEMINI"
    asked_fields = {q.field_name for q in draft.questions}
    assert "phone" not in asked_fields
    assert "dropoff_location" in asked_fields
    for q in draft.questions:
        assert not SRI05ClarificationService.contains_unfounded_commitment(q.question)
    assert not SRI05ClarificationService.contains_unfounded_commitment(
        draft.handover_summary.need_summary
    )


def test_sri05_review_optimistic_lock_and_kill_switch(
    db_session: Session, seed_test_users, monkeypatch
):
    sal = seed_test_users["sal"]
    future_pickup = (datetime.now(HCM_TZ) + timedelta(hours=36)).strftime("%Y-%m-%dT%H:%M")
    req = ServiceRequestIntakeService(db_session).create_internal_request(
        {
            "service_type": "RENTAL",
            "customer_name": "Cty Test Lock SRI05",
            "contact_name": "Chị Hoa",
            "phone": "0912000111",
            "desired_vehicle_type": "Xe 3.5T",
            "expected_start_time": future_pickup,
            "expected_end_time": (datetime.now(HCM_TZ) + timedelta(hours=72)).strftime("%Y-%m-%dT%H:%M"),
            "rental_purpose": "Thuê xe chạy tuyến",
        },
        actor_user_id=sal.id,
        actor_username=sal.username,
    )

    svc = SRI05ClarificationService(db_session)
    draft = svc.generate_clarification(
        request_code=req.request_code,
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    assert draft.version == 1
    assert "handover_location" in draft.missing_fields

    # Review with rating=5
    reviewed = svc.review_clarification(
        draft_id=draft.draft_id,
        payload=ClarificationReviewInput(
            action="EDITED",
            final_questions=["Chị cho biết nơi bàn giao xe cụ thể?"],
            final_handover_summary="Tóm tắt đã sửa bởi SAL",
            usefulness_rating=5,
            version=1,
        ),
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    assert reviewed.review_status == "EDITED"
    assert reviewed.usefulness_rating == 5
    assert reviewed.version == 2

    log = db_session.query(AIInteractionLog).filter(AIInteractionLog.id == draft.ai_interaction_id).first()
    assert log is not None and log.feedback_status == "EDITED"

    # Stale version raises ConflictError
    with pytest.raises(ConflictError):
        svc.review_clarification(
            draft_id=draft.draft_id,
            payload=ClarificationReviewInput(action="ACCEPTED", version=1),
            actor_user_id=sal.id,
            actor_username=sal.username,
            actor_role="SAL",
        )

    # Non-SAL rejected
    with pytest.raises(PermissionDeniedError):
        svc.generate_clarification(
            request_code=req.request_code,
            actor_user_id=sal.id,
            actor_username="dsp_test",
            actor_role="DSP",
        )

    # Kill switch disabled
    monkeypatch.setattr(settings, "SRI05_ENABLED", False)
    with pytest.raises(BusinessRuleViolationError):
        svc.generate_clarification(
            request_code=req.request_code,
            actor_user_id=sal.id,
            actor_username=sal.username,
            actor_role="SAL",
        )


def test_sri05_inline_conflict_invalid_phone_and_weight_mismatch(
    db_session: Session, seed_test_users
):
    from src.models.service_request import ServiceRequest

    sal = seed_test_users["sal"]
    future_pickup = (datetime.now(HCM_TZ) + timedelta(hours=36)).strftime("%Y-%m-%dT%H:%M")
    req = ServiceRequestIntakeService(db_session).create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Công ty ABCD",
            "contact_name": "Quân",
            "phone": "0909123456",
            "pickup_location": "Thanh Hoa",
            "dropoff_location": "Ha Noi",
            "cargo_description": "Hàng đông lạnh",
            "estimated_weight_kg": 300,
            "expected_pickup_time": future_pickup,
            "notes": "Can gui gap 3 tan hang",
        },
        actor_user_id=sal.id,
        actor_username=sal.username,
    )
    # Simulate an 8-digit phone stored on the request
    row = db_session.query(ServiceRequest).filter(ServiceRequest.id == req.id).first()
    row.phone_raw = "09821344"
    row.phone_normalized = "09821344"
    db_session.commit()

    draft = SRI05ClarificationService(db_session).generate_clarification(
        request_code=req.request_code,
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    assert len(draft.conflict_items) == 2
    assert any("09821344" in c for c in draft.conflict_items)
    assert any("3 tấn" in c and "300" in c for c in draft.conflict_items)
    assert len(draft.questions) == 2
