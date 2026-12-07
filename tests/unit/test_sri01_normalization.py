from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import (
    BusinessRuleViolationError,
    ConflictError,
    PermissionDeniedError,
)
from src.models.service_request import ServiceRequest
from src.services.ai_gateway import AIGateway
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.sri01_normalization_service import SRI01NormalizationService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


class _CorruptingProvider:
    """Mock LLM provider that tries to mutate a phone number to test integrity validator."""

    model_name = "gemini-mock-corrupt"

    def generate_json(self, *, system_instruction: str, user_data: str, response_schema):
        return {
            "normalized_text": "Cần chuyển 1500 kg hàng lúc 08:30 ngày 05/12, SĐT 0999999999",
            "warnings": [],
        }


def _create_sample_request(db_session: Session, sal_user, *, notes: str) -> ServiceRequest:
    future_pickup = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    detail = ServiceRequestIntakeService(db_session).create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": "Công ty Test SRI01",
            "contact_name": "Anh Tuấn",
            "phone": "0909123456",
            "pickup_location": "Kho Tân Bình",
            "dropoff_location": "KCN Sóng Thần",
            "cargo_description": "Hàng đóng thùng",
            "estimated_weight_kg": 1500,
            "expected_pickup_time": future_pickup,
            "notes": notes,
        },
        actor_user_id=sal_user.id,
        actor_username=sal_user.username,
    )
    return db_session.query(ServiceRequest).filter(ServiceRequest.request_code == detail.request_code).one()


def test_sri01_deterministic_normalization_and_non_destructive(db_session: Session, seed_test_users):
    sal = seed_test_users["sal"]
    raw_notes = "can chuyen   1.5tan  hang   tu kho tb ve bd luc 8h30 ngay 5/12, sdt +84 909 123 456, xe 51C-123.45"
    req = _create_sample_request(db_session, sal, notes=raw_notes)

    svc = SRI01NormalizationService(db_session, gateway=AIGateway(provider=None))
    res = svc.normalize_request(
        req.request_code,
        source_text=raw_notes,
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    assert res.review_status == "PENDING_REVIEW"
    assert res.used_fallback is True
    assert "1500 kg" in res.normalized_text
    assert "08:30" in res.normalized_text
    assert "05/12" in res.normalized_text
    assert "0909123456" in res.normalized_text
    assert "51C-123.45" in res.normalized_text
    assert len(res.changes) >= 1

    # Original ServiceRequest notes must remain completely untouched
    db_session.refresh(req)
    assert req.notes == raw_notes


def test_sri01_ambiguity_warnings_preserved_untouched(db_session: Session, seed_test_users):
    sal = seed_test_users["sal"]
    raw = "Chuyển khoảng 2-3 tấn hàng chiều mai từ Quận 7"
    req = _create_sample_request(db_session, sal, notes=raw)

    svc = SRI01NormalizationService(db_session, gateway=AIGateway(provider=None))
    res = svc.normalize_request(
        req.request_code,
        source_text=raw,
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    assert "2-3 tấn" in res.normalized_text
    assert len(res.warnings) >= 2


def test_sri01_integrity_validator_reverts_corrupted_identifier(db_session: Session, seed_test_users):
    sal = seed_test_users["sal"]
    raw = "Chuyển 1.5 tấn hàng lúc 8h30 ngày 5/12, SĐT 0909 123 456"
    req = _create_sample_request(db_session, sal, notes=raw)

    gw = AIGateway(provider=_CorruptingProvider(), ai_enabled=True, sri01_enabled=True)
    svc = SRI01NormalizationService(db_session, gateway=gw)
    res = svc.normalize_request(
        req.request_code,
        source_text=raw,
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    assert "0909123456" in res.normalized_text
    assert "0999999999" not in res.normalized_text
    assert any("Hậu kiểm toàn vẹn" in w for w in res.warnings)


def test_sri01_review_a1_lifecycle_and_optimistic_lock(db_session: Session, seed_test_users):
    sal = seed_test_users["sal"]
    dsp = seed_test_users["dsp"]
    mgr = seed_test_users["mgr"]
    req = _create_sample_request(db_session, sal, notes="Chuyển 2 tấn hàng 8h30")
    svc = SRI01NormalizationService(db_session, gateway=AIGateway(provider=None))

    # Non-SAL rejected
    with pytest.raises(PermissionDeniedError):
        svc.normalize_request(req.request_code, actor_user_id=dsp.id, actor_username=dsp.username, actor_role="DSP")

    # Empty text rejected
    with pytest.raises(BusinessRuleViolationError):
        svc.normalize_request(req.request_code, source_text="   ", actor_user_id=sal.id, actor_username=sal.username, actor_role="SAL")

    n1 = svc.normalize_request(req.request_code, actor_user_id=sal.id, actor_username=sal.username, actor_role="SAL")
    # EDITED requires non-empty final_text
    with pytest.raises(BusinessRuleViolationError):
        svc.review_normalization(
            n1.id, decision="EDITED", final_text="  ", review_note=None, version=n1.version,
            actor_user_id=sal.id, actor_username=sal.username, actor_role="SAL",
        )
    # Stale version raises ConflictError
    with pytest.raises(ConflictError):
        svc.review_normalization(
            n1.id, decision="ACCEPTED", final_text=None, review_note=None, version=n1.version + 99,
            actor_user_id=sal.id, actor_username=sal.username, actor_role="SAL",
        )

    reviewed = svc.review_normalization(
        n1.id, decision="EDITED", final_text="Chuyển 2000 kg hàng lúc 08:30", review_note="Đã sửa nhẹ",
        version=n1.version, actor_user_id=sal.id, actor_username=sal.username, actor_role="SAL",
    )
    assert reviewed.review_status == "EDITED"
    assert reviewed.final_text == "Chuyển 2000 kg hàng lúc 08:30"

    # Double review blocked
    with pytest.raises(BusinessRuleViolationError):
        svc.review_normalization(
            n1.id, decision="ACCEPTED", final_text=None, review_note=None, version=reviewed.version,
            actor_user_id=sal.id, actor_username=sal.username, actor_role="SAL",
        )

    # MGR can read AI logs with feedback_status synced
    logs, total = svc.list_ai_logs(actor_role="MGR", entity_code=req.request_code)
    assert total == 1
    assert logs[0].feedback_status == "EDITED"


def test_sri01_integrity_allows_accent_restoration_on_money():
    raw = "can chuyen 1.5tan hang, gia 5 trieu, xe 51D-999.88"
    rule_text, _ = SRI01NormalizationService.deterministic_normalize(raw)

    # Accent restoration on currency unit ('5 trieu' -> '5 triệu') must preserve Gemini output
    cand_ok = "Cần chuyển 1500 kg hàng, giá 5 triệu, xe 51D-999.88"
    validated_ok, warnings_ok = SRI01NormalizationService.validate_integrity(raw, cand_ok, rule_text)
    assert validated_ok == cand_ok
    assert warnings_ok == []

    # Mutating the actual monetary amount ('5 trieu' -> '6 triệu') must still be reverted
    cand_bad = "Cần chuyển 1500 kg hàng, giá 6 triệu, xe 51D-999.88"
    validated_bad, warnings_bad = SRI01NormalizationService.validate_integrity(raw, cand_bad, rule_text)
    assert validated_bad == rule_text
    assert any("money" in w for w in warnings_bad)
