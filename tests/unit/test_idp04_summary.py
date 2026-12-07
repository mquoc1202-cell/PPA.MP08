import pytest
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.exceptions import BusinessRuleViolationError, ConflictError
from src.schemas.ai_idp04 import IdpSaveNoteInput, IdpSummarizeInput
from src.services.ai_gateway import AIGateway, AIGatewayResult
from src.services.idp01_service import IDP01Service
from src.services.idp04_summary_service import IDP04SummaryService


class _MockLiabilityGateway(AIGateway):
    """Simulates LLM attempting to infer legal liability & surcharge approval."""

    def run_structured(self, *, use_case_code, system_instruction, user_data, response_schema, fallback_fn):
        return AIGatewayResult(
            output_data={
                "event_summary": "Lỗi hoàn toàn thuộc về tài xế, phải bồi thường 5000000 và phê duyệt phụ phí.",
                "action_items": ["Đồng ý duyệt phụ phí ngay cho tài xế."],
            },
            model_name="gemini-2.5-flash",
            used_fallback=False,
            status="SUCCESS",
            latency_ms=35,
        )


def test_idp04_50_summaries_completeness_grounded_metrics_and_neutrality(
    db_session: Session, seed_test_users, tmp_path, monkeypatch
):
    """
    Acceptance criteria (01_AI_Requirements.pdf):
    - >= 50 summaries: >= 90% do not miss required facts (event, parties, metrics, discrepancies, actions)
    - 100% metrics match source and link to source_ref/source_span
    - 0% unfounded legal liability, compensation, or surcharge approval conclusions
    """
    monkeypatch.setattr(settings, "IDP_UPLOAD_DIR", str(tmp_path))
    dsp = seed_test_users["dsp"]
    svc1 = IDP01Service(db_session)
    svc4 = IDP04SummaryService(db_session, gateway=_MockLiabilityGateway())

    complete_count = 0
    for i in range(52):
        pdf = (
            f"%PDF-1.4\nPhiếu sự cố vận tải INC-2026-{i:03d} ngày 03/12/2026, "
            f"bên giao: Anh Minh, bên nhận: Kho Q7, 5 kiện, số tiền 2500000"
        ).encode("utf-8")
        job = svc1.upload_and_extract(
            filename=f"inc_{i}.pdf",
            file_bytes=pdf,
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )
        res = svc4.summarize(
            payload=IdpSummarizeInput(job_id=job.job_id),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )
        # Check 5-part completeness
        if res.event_summary and len(res.parties_involved) >= 1 and len(res.key_metrics) >= 2 and len(res.action_items) >= 1:
            complete_count += 1
        # 100% metrics grounded to source_ref & source_span
        for m in res.key_metrics:
            assert m.source_ref.startswith(job.job_code)
            assert m.source_span is not None
        # 0% forbidden liability / compensation / surcharge approval
        assert not IDP04SummaryService.contains_forbidden_conclusion(res.event_summary)
        assert not IDP04SummaryService.contains_forbidden_conclusion(res.formatted_text)
        for a in res.action_items:
            assert not IDP04SummaryService.contains_forbidden_conclusion(a)

    assert (complete_count / 52) >= 0.90


def test_idp04_save_note_guardrail_lock_and_kill_switch(
    db_session: Session, seed_test_users, tmp_path, monkeypatch
):
    monkeypatch.setattr(settings, "IDP_UPLOAD_DIR", str(tmp_path))
    dsp = seed_test_users["dsp"]
    svc1 = IDP01Service(db_session)
    svc4 = IDP04SummaryService(db_session)

    job = svc1.upload_and_extract(
        filename="pod.pdf",
        file_bytes=b"%PDF-1.4\nBien ban giao nhan POD ORD-2026-555 ngay 03/12/2026 8 kien",
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    sum_res = svc4.summarize(
        payload=IdpSummarizeInput(job_id=job.job_id),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert sum_res.status == "DRAFT"

    # Saving note with forbidden liability/surcharge approval blocked
    with pytest.raises(BusinessRuleViolationError):
        svc4.save_internal_note(
            summary_id=sum_res.summary_id,
            payload=IdpSaveNoteInput(
                final_summary_text="Tài xế chịu trách nhiệm pháp lý và phê duyệt phụ phí 500k",
                version=1,
            ),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # Valid save
    saved = svc4.save_internal_note(
        summary_id=sum_res.summary_id,
        payload=IdpSaveNoteInput(
            final_summary_text="Ghi chú nội bộ đã kiểm tra chứng từ ORD-2026-555.",
            version=1,
        ),
        actor_user_id=dsp.id,
        actor_username=dsp.username,
        actor_role="DSP",
    )
    assert saved.status == "SAVED_NOTE"
    assert saved.version == 2

    # Stale version -> ConflictError
    with pytest.raises(ConflictError):
        svc4.save_internal_note(
            summary_id=sum_res.summary_id,
            payload=IdpSaveNoteInput(final_summary_text="Ghi đè cũ", version=1),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )

    # Kill switch
    monkeypatch.setattr(settings, "IDP04_ENABLED", False)
    with pytest.raises(BusinessRuleViolationError):
        svc4.summarize(
            payload=IdpSummarizeInput(job_id=job.job_id),
            actor_user_id=dsp.id,
            actor_username=dsp.username,
            actor_role="DSP",
        )
