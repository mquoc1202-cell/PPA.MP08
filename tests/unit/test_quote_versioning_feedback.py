from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError
from src.core.seed import seed_demo_customers, seed_public_contents
from src.models.customer import CustomerStatus
from src.models.quote import Quote
from src.schemas.quote import QuoteLineInput
from src.services.customer_service import ConcurrencyConflictError, CustomerService
from src.services.quote_service import MAX_EVIDENCE_BYTES, QuoteService
from src.services.sales_intake_service import ServiceRequestIntakeService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def _future_iso(hours: int = 24) -> str:
    return (datetime.now(HCM_TZ) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _past_iso(hours: int = 3) -> str:
    return (datetime.now(HCM_TZ) - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


def _prepare_clarifying_request(db: Session, sal_user_id: int) -> tuple[str, int]:
    seed_public_contents(db)
    seed_demo_customers(db)
    intake = ServiceRequestIntakeService(db)
    cust_svc = CustomerService(db)
    cust, _ = cust_svc.list_customers(status="ACTIVE", search="CUS-DEMO-001")
    created = intake.create_internal_request(
        {
            "service_type": "FREIGHT",
            "customer_name": cust[0].name,
            "contact_name": "Anh Minh",
            "phone": "0912345678",
            "customer_id": cust[0].id,
            "pickup_location": "Quận 7, TP.HCM",
            "dropoff_location": "Bình Dương",
            "cargo_description": "Hàng máy móc",
            "estimated_weight_kg": 1200,
            "expected_pickup_time": _future_iso(24),
        },
        actor_user_id=sal_user_id,
        actor_username="sal_test",
    )
    clar = intake.transition_status(
        created.request_code,
        target_status="CLARIFYING",
        reason=None,
        version=created.version,
        actor_user_id=sal_user_id,
        actor_username="sal_test",
    )
    return clar.request_code, cust[0].id


def test_revise_quote_inheritance_superseding_and_lock_after_accepted(
    db_session: Session, seed_test_users, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("QUOTE_FEEDBACK_UPLOAD_DIR", str(tmp_path))
    req_code, _ = _prepare_clarifying_request(db_session, seed_test_users["sal"].id)
    qsvc = QuoteService(db_session)
    sal_id = seed_test_users["sal"].id
    today_hcm = datetime.now(HCM_TZ).date()

    # v1 DRAFT -> SENT
    v1_draft = qsvc.create_draft_quote(
        request_code=req_code,
        scope_summary="Vận tải v1",
        expected_schedule_summary="Tuần sau",
        valid_until=today_hcm + timedelta(days=5),
        conditions="Điều kiện v1",
        internal_notes="Nội bộ v1",
        lines=[QuoteLineInput(description="Cước chính v1", unit="Chuyến", quantity=Decimal("1"), unit_price_vnd=3000000)],
        actor_user_id=sal_id,
        actor_username="sal_test",
    )
    # Cannot revise a DRAFT directly
    with pytest.raises(BusinessRuleViolationError, match="SENT, REJECTED hoặc EXPIRED"):
        qsvc.revise_quote(v1_draft.quote_code, actor_user_id=sal_id, actor_username="sal_test")

    v1 = qsvc.issue_quote(v1_draft.quote_code, version=v1_draft.version, actor_user_id=sal_id, actor_username="sal_test")

    # Revise v1 (SENT) -> v2 (DRAFT linked to v1)
    v2_draft = qsvc.revise_quote(v1.quote_code, actor_user_id=sal_id, actor_username="sal_test")
    assert v2_draft.status == "DRAFT"
    assert v2_draft.version_number == 2
    assert v2_draft.parent_quote_code == v1.quote_code
    assert v2_draft.total_amount_vnd == 3000000

    # Edit v2 & issue -> v1 becomes SUPERSEDED, both readable in version_history
    v2_draft = qsvc.update_draft_quote(
        v2_draft.quote_code,
        version=v2_draft.version,
        scope_summary="Vận tải v2 giảm giá",
        expected_schedule_summary="Tuần sau",
        valid_until=today_hcm + timedelta(days=7),
        conditions="Điều kiện v2",
        internal_notes=None,
        lines=[QuoteLineInput(description="Cước chính v2", unit="Chuyến", quantity=Decimal("1"), unit_price_vnd=2750000)],
        actor_user_id=sal_id,
        actor_username="sal_test",
    )
    v2 = qsvc.issue_quote(v2_draft.quote_code, version=v2_draft.version, actor_user_id=sal_id, actor_username="sal_test")
    assert qsvc.get_quote_detail(v1.quote_code).status == "SUPERSEDED"
    assert len(v2.version_history) == 2

    # Customer REJECTS v2
    v2_rej = qsvc.record_feedback(
        v2.quote_code,
        outcome="REJECTED",
        contact_channel="PHONE",
        actual_feedback_at=_past_iso(2),
        feedback_content="Khách đề nghị giảm thêm 150k",
        version=v2.version,
        actor_user_id=sal_id,
        actor_username="sal_test",
    )
    assert v2_rej.status == "REJECTED"
    assert v2_rej.can_revise is True

    # Revise EXPIRED quote resets valid_until cleanly when source expired
    row_v2 = db_session.query(Quote).filter(Quote.quote_code == v2.quote_code).first()
    row_v2.valid_until = today_hcm - timedelta(days=2)
    db_session.commit()
    db_session.expire_all()

    v3_draft = qsvc.revise_quote(v2.quote_code, actor_user_id=sal_id, actor_username="sal_test")
    assert v3_draft.version_number == 3
    assert v3_draft.parent_quote_code == v2.quote_code
    assert date.fromisoformat(v3_draft.valid_until_iso) >= today_hcm

    # Also keep a second lingering draft before v3 is ACCEPTED to verify lingering drafts lock after ACCEPTED
    lingering_draft = qsvc.create_draft_quote(
        request_code=req_code,
        scope_summary="Bản nháp dự phòng",
        expected_schedule_summary="Tuần sau",
        valid_until=today_hcm + timedelta(days=5),
        conditions="Điều kiện chuẩn",
        internal_notes=None,
        lines=[QuoteLineInput(description="Phí", unit="Chuyến", quantity=Decimal("1"), unit_price_vnd=2500000)],
        actor_user_id=sal_id,
        actor_username="sal_test",
    )

    v3 = qsvc.issue_quote(v3_draft.quote_code, version=v3_draft.version, actor_user_id=sal_id, actor_username="sal_test")
    v3_acc = qsvc.record_feedback(
        v3.quote_code,
        outcome="ACCEPTED",
        contact_channel="EMAIL",
        actual_feedback_at=_past_iso(1),
        feedback_content="Khách đồng ý chốt đơn qua email",
        version=v3.version,
        evidence_filename="xac_nhan.pdf",
        evidence_bytes=b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF",
        actor_user_id=sal_id,
        actor_username="sal_test",
    )
    assert v3_acc.status == "ACCEPTED"
    assert v3_acc.can_revise is False
    assert v3_acc.feedback is not None and v3_acc.feedback.has_evidence is True

    # After ACCEPTED: revising, creating new drafts, or issuing lingering draft are ALL blocked (SAL-05 AC5)
    with pytest.raises(BusinessRuleViolationError, match="ACCEPTED"):
        qsvc.revise_quote(v3.quote_code, actor_user_id=sal_id, actor_username="sal_test")
    with pytest.raises(BusinessRuleViolationError, match="ACCEPTED"):
        qsvc.issue_quote(
            lingering_draft.quote_code,
            version=lingering_draft.version,
            actor_user_id=sal_id,
            actor_username="sal_test",
        )


def test_feedback_br04_guards_actual_time_and_nfr07_file_validation(
    db_session: Session, seed_test_users, tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("QUOTE_FEEDBACK_UPLOAD_DIR", str(tmp_path))
    req_code, cust_id = _prepare_clarifying_request(db_session, seed_test_users["sal"].id)
    qsvc = QuoteService(db_session)
    cust_svc = CustomerService(db_session)
    sal_id = seed_test_users["sal"].id
    today_hcm = datetime.now(HCM_TZ).date()

    draft = qsvc.create_draft_quote(
        request_code=req_code,
        scope_summary="Kiểm tra BR-04 & NFR-07",
        expected_schedule_summary="Mai",
        valid_until=today_hcm + timedelta(days=3),
        conditions="Điều kiện chuẩn",
        internal_notes=None,
        lines=[QuoteLineInput(description="Cước", unit="Chuyến", quantity=Decimal("1"), unit_price_vnd=1500000)],
        actor_user_id=sal_id,
        actor_username="sal_test",
    )

    # BR-04: Reject feedback on DRAFT
    with pytest.raises(BusinessRuleViolationError, match="BR-04"):
        qsvc.record_feedback(
            draft.quote_code,
            outcome="ACCEPTED",
            contact_channel="PHONE",
            actual_feedback_at=None,
            feedback_content="Chấp thuận nháp",
            version=draft.version,
            actor_user_id=sal_id,
            actor_username="sal_test",
        )

    sent = qsvc.issue_quote(draft.quote_code, version=draft.version, actor_user_id=sal_id, actor_username="sal_test")

    # SRS Sec 5: Reject future actual_feedback_at
    with pytest.raises(BusinessRuleViolationError, match="tương lai"):
        qsvc.record_feedback(
            sent.quote_code,
            outcome="ACCEPTED",
            contact_channel="PHONE",
            actual_feedback_at=_future_iso(2),
            feedback_content="Tương lai",
            version=sent.version,
            actor_user_id=sal_id,
            actor_username="sal_test",
        )

    # Require content or evidence file
    with pytest.raises(BusinessRuleViolationError, match="bằng chứng"):
        qsvc.record_feedback(
            sent.quote_code,
            outcome="ACCEPTED",
            contact_channel="PHONE",
            actual_feedback_at=_past_iso(1),
            feedback_content="",
            version=sent.version,
            actor_user_id=sal_id,
            actor_username="sal_test",
        )

    # NFR-07: Reject spoofed extension/magic bytes, forbidden extension, and oversized > 5MB
    with pytest.raises(BusinessRuleViolationError, match="NFR-07"):
        qsvc.record_feedback(
            sent.quote_code,
            outcome="ACCEPTED",
            contact_channel="EMAIL",
            actual_feedback_at=None,
            feedback_content="Tệp giả",
            version=sent.version,
            evidence_filename="malicious.html",
            evidence_bytes=b"<script>alert(1)</script>",
            actor_user_id=sal_id,
            actor_username="sal_test",
        )
    with pytest.raises(BusinessRuleViolationError, match="NFR-07"):
        qsvc.record_feedback(
            sent.quote_code,
            outcome="ACCEPTED",
            contact_channel="EMAIL",
            actual_feedback_at=None,
            feedback_content="PDF giả HTML",
            version=sent.version,
            evidence_filename="fake.pdf",
            evidence_bytes=b"<html>not a pdf</html>",
            actor_user_id=sal_id,
            actor_username="sal_test",
        )
    with pytest.raises(BusinessRuleViolationError, match="5 MB"):
        qsvc.record_feedback(
            sent.quote_code,
            outcome="ACCEPTED",
            contact_channel="EMAIL",
            actual_feedback_at=None,
            feedback_content="Quá dung lượng",
            version=sent.version,
            evidence_filename="huge.pdf",
            evidence_bytes=b"%PDF-" + (b"0" * MAX_EVIDENCE_BYTES),
            actor_user_id=sal_id,
            actor_username="sal_test",
        )

    # Concurrency conflict on stale version
    with pytest.raises(ConcurrencyConflictError):
        qsvc.record_feedback(
            sent.quote_code,
            outcome="ACCEPTED",
            contact_channel="PHONE",
            actual_feedback_at=None,
            feedback_content="Xung đột phiên bản",
            version=sent.version + 99,
            actor_user_id=sal_id,
            actor_username="sal_test",
        )

    # Reject ACCEPTED if customer became INACTIVE after issuance
    cust_svc.change_status(cust_id, CustomerStatus.INACTIVE.value, "Test INACTIVE", actor_user_id=sal_id, actor_username="sal_test")
    with pytest.raises(BusinessRuleViolationError, match="INACTIVE"):
        qsvc.record_feedback(
            sent.quote_code,
            outcome="ACCEPTED",
            contact_channel="PHONE",
            actual_feedback_at=None,
            feedback_content="Khách đã ngưng",
            version=sent.version,
            actor_user_id=sal_id,
            actor_username="sal_test",
        )
    cust_svc.change_status(cust_id, CustomerStatus.ACTIVE.value, "Mở lại", actor_user_id=sal_id, actor_username="sal_test")

    # BR-04: Expired SENT quote (valid_until < today_hcm) CANNOT be ACCEPTED or REJECTED
    q_row = db_session.query(Quote).filter(Quote.quote_code == sent.quote_code).first()
    q_row.valid_until = today_hcm - timedelta(days=1)
    db_session.commit()
    db_session.expire_all()
    with pytest.raises(BusinessRuleViolationError, match="quá hạn hiệu lực"):
        qsvc.record_feedback(
            sent.quote_code,
            outcome="ACCEPTED",
            contact_channel="PHONE",
            actual_feedback_at=None,
            feedback_content="Chốt quá hạn",
            version=sent.version,
            actor_user_id=sal_id,
            actor_username="sal_test",
        )
