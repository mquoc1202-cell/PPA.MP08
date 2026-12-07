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
from src.services.sri02_duplicate_service import SRI02DuplicateService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _mk_req(
    db: Session,
    sal_user,
    *,
    name: str,
    phone: str,
    service_type: str = "FREIGHT",
    pickup: str = "Kho Tân Bình",
    dropoff: str = "Cảng Cát Lái",
    cargo: str = "Thùng hàng điện máy",
):
    future_pickup = (datetime.now(HCM_TZ) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    payload = {
        "service_type": service_type,
        "customer_name": name,
        "contact_name": "Liên hệ",
        "phone": phone,
        "pickup_location": pickup,
        "dropoff_location": dropoff,
        "cargo_description": cargo,
        "estimated_weight_kg": 1000,
        "expected_pickup_time": future_pickup,
    }
    if service_type == "RENTAL":
        payload = {
            "service_type": "RENTAL",
            "customer_name": name,
            "contact_name": "Liên hệ",
            "phone": phone,
            "desired_vehicle_type": "Xe 3.5T",
            "expected_start_time": future_pickup,
            "expected_end_time": (datetime.now(HCM_TZ) + timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M"),
            "rental_purpose": cargo,
        }
    return ServiceRequestIntakeService(db).create_internal_request(
        payload, actor_user_id=sal_user.id, actor_username=sal_user.username
    )


def test_sri02_top_5_limit_and_no_auto_merge(db_session: Session, seed_test_users):
    sal = seed_test_users["sal"]
    # Create 7 similar requests with same phone & service_type
    created = [
        _mk_req(db_session, sal, name=f"Khách Trùng {i}", phone="0909555666")
        for i in range(7)
    ]
    target = created[-1]

    svc = SRI02DuplicateService(db_session, gateway=AIGateway(provider=None))
    res = svc.check_duplicates(
        target.request_code,
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    assert len(res.candidates) == 5
    assert all(c.candidate_request_code != target.request_code for c in res.candidates)
    assert all(len(c.match_reasons) >= 1 for c in res.candidates)
    # All 7 requests still exist independently (no auto-merge)
    assert db_session.query(ServiceRequest).count() == 7


def test_sri02_decision_feedback_and_metrics(db_session: Session, seed_test_users):
    sal = seed_test_users["sal"]
    dsp = seed_test_users["dsp"]
    r1 = _mk_req(db_session, sal, name="Khách A", phone="0909888111")
    r2 = _mk_req(db_session, sal, name="Khách A", phone="0909888111")
    _mk_req(db_session, sal, name="Khách Khác", phone="0911222333", service_type="RENTAL", cargo="Thuê xe tháng")

    svc = SRI02DuplicateService(db_session, gateway=AIGateway(provider=None))
    with pytest.raises(PermissionDeniedError):
        svc.check_duplicates(r2.request_code, actor_user_id=dsp.id, actor_username=dsp.username, actor_role="DSP")

    res = svc.check_duplicates(
        r2.request_code, actor_user_id=sal.id, actor_username=sal.username, actor_role="SAL"
    )
    assert len(res.candidates) == 1
    cand = res.candidates[0]
    assert cand.candidate_request_code == r1.request_code

    # Stale version conflict
    with pytest.raises(ConflictError):
        svc.record_decision(
            cand.id, decision="CONFIRMED_DUPLICATE", decision_note="Trùng", version=cand.version + 5,
            actor_user_id=sal.id, actor_username=sal.username, actor_role="SAL",
        )

    decided = svc.record_decision(
        cand.id, decision="CONFIRMED_DUPLICATE", decision_note="Khách gửi 2 lần", version=cand.version,
        actor_user_id=sal.id, actor_username=sal.username, actor_role="SAL",
    )
    assert decided.decision_status == "CONFIRMED_DUPLICATE"

    # Double decision blocked
    with pytest.raises(BusinessRuleViolationError):
        svc.record_decision(
            cand.id, decision="NOT_DUPLICATE", decision_note=None, version=decided.version,
            actor_user_id=sal.id, actor_username=sal.username, actor_role="SAL",
        )

    metrics = svc.get_metrics(actor_role="MGR")
    assert metrics.total_checks == 1
    assert metrics.confirmed_duplicate_count == 1
    assert metrics.pending_ignored_count == 0
    assert metrics.ignored_rate == 0.0


def test_sri02_vietnamese_accent_insensitive_matching_and_meta(db_session: Session, seed_test_users):
    sal = seed_test_users["sal"]
    # Different phone numbers so match depends on service_type + time + Vietnamese route/cargo tokens
    r_accented = _mk_req(
        db_session,
        sal,
        name="Công ty A",
        phone="0901111222",
        pickup="Kho Tân Bình",
        dropoff="Cảng Cát Lái",
        cargo="Hàng thùng điện máy",
    )
    r_unaccented = _mk_req(
        db_session,
        sal,
        name="Cong ty B",
        phone="0908888999",
        pickup="kho tan binh",
        dropoff="cang cat lai",
        cargo="hang thung dien may",
    )

    svc = SRI02DuplicateService(db_session, gateway=AIGateway(provider=None))
    res = svc.check_duplicates(
        r_unaccented.request_code,
        actor_user_id=sal.id,
        actor_username=sal.username,
        actor_role="SAL",
    )
    assert any(c.candidate_request_code == r_accented.request_code for c in res.candidates)
    matched = next(c for c in res.candidates if c.candidate_request_code == r_accented.request_code)
    assert "Địa điểm hoặc nội dung hàng hóa tương đồng" in matched.match_reasons

    meta = svc.get_latest_check_meta(r_unaccented.request_code)
    assert meta is not None
    assert meta["interaction_code"] == res.interaction_code
    assert meta["pipeline_version"] == "sri02-v1.0"
