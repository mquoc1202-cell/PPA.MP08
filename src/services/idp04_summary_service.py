import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.exceptions import (
    BusinessRuleViolationError,
    ConflictError,
    EntityNotFoundError,
    PermissionDeniedError,
)
from src.models.ai_interaction_log import AIInteractionLog
from src.models.idp_document import IdpIncidentSummary
from src.models.trip_issue import TripIssue
from src.repositories.ai_repo import AIRepository
from src.schemas.ai_idp04 import (
    Idp04MetricsResponse,
    IdpSaveNoteInput,
    IdpSummarizeInput,
    IdpSummaryMetricItem,
    IdpSummaryResponse,
)
from src.services.ai_gateway import AIGateway
from src.services.oka01_knowledge_service import ALL_OKA_ROLES

logger = logging.getLogger(__name__)

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PIPELINE_VERSION = "idp04-v1.0"

_FORBIDDEN_LIABILITY_PATTERNS = [
    re.compile(r"chịu\s*trách\s*nhiệm\s*pháp\s*lý", re.I),
    re.compile(r"lỗi\s*(?:hoàn\s*toàn\s*)?thuộc\s*về", re.I),
    re.compile(r"phải\s*bồi\s*thường|kết\s*luận\s*bồi\s*thường|bồi\s*thường\s*\d+", re.I),
    re.compile(r"(?:đồng\s*ý|xác\s*nhận|phê)\s*duyệt\s*phụ\s*phí|duyệt\s*phụ\s*phí", re.I),
]

_GEMINI_IDP04_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "event_summary": {"type": "string"},
        "action_items": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["event_summary", "action_items"],
}


class IDP04SummaryService:
    """
    IDP-04: Document & Incident Summary (01_AI_Requirements.pdf).
    - Generates 5-part summary: event, parties, grounded metrics, discrepancies, action items
    - 100% metrics linked to source_ref / source_span
    - Strictly blocks legal liability conclusions, compensation rulings, or surcharge approvals
    - Allows user edit before saving as internal note (version optimistic lock)
    """

    def __init__(self, db: Session, *, gateway: Optional[AIGateway] = None):
        self.db = db
        self.repo = AIRepository(db)
        self.gateway = gateway or AIGateway()

    @staticmethod
    def _format_hcm(dt: Optional[datetime]) -> Optional[str]:
        if dt is None:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(HCM_TZ).strftime("%d/%m/%Y %H:%M")

    @staticmethod
    def contains_forbidden_conclusion(text: str) -> bool:
        return any(p.search(text or "") for p in _FORBIDDEN_LIABILITY_PATTERNS)

    @classmethod
    def sanitize_neutral(cls, text: str, fallback: str) -> str:
        if not text or cls.contains_forbidden_conclusion(text):
            return fallback
        return text.strip()

    def summarize(
        self,
        *,
        payload: IdpSummarizeInput,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: str,
    ) -> IdpSummaryResponse:
        if actor_role not in ALL_OKA_ROLES:
            raise PermissionDeniedError("Vai trò không có quyền tạo tóm tắt IDP-04.")
        if not settings.IDP04_ENABLED:
            raise BusinessRuleViolationError("Tính năng AI IDP-04 hiện đang tạm tắt (IDP04_ENABLED=false).")
        if payload.job_id is None and payload.trip_issue_id is None:
            raise BusinessRuleViolationError("Vui lòng cung cấp job_id chứng từ hoặc trip_issue_id sự cố.")

        parties: List[str] = []
        metrics: List[IdpSummaryMetricItem] = []
        discrepancies: List[str] = []
        actions: List[str] = []
        event_parts: List[str] = []
        entity_code = "SUMMARY"

        if payload.job_id is not None:
            job = self.repo.get_idp_job_by_id(payload.job_id)
            if not job:
                raise EntityNotFoundError(f"Không tìm thấy job chứng từ #{payload.job_id}.")
            entity_code = job.job_code
            event_parts.append(f"Chứng từ {job.doc_type} ({job.original_filename}, mã job {job.job_code})")

            raw_json = job.reviewed_fields_json if job.reviewed_fields_json is not None else job.extracted_fields_json
            for f in json.loads(raw_json or "[]"):
                fname = str(f.get("field_name") or "")
                flabel = str(f.get("field_label") or fname)
                val = f.get("value")
                span = f.get("source_span")
                if val is not None and str(val).strip():
                    if fname in ("sender_party", "receiver_party"):
                        parties.append(f"{flabel}: {val}")
                    if fname in ("reference_code", "document_date", "quantity", "unit", "kilometers", "amount_vnd"):
                        metrics.append(
                            IdpSummaryMetricItem(
                                label=flabel,
                                value=str(val),
                                source_ref=f"{job.job_code}:{fname}",
                                source_span=str(span) if span else str(val),
                            )
                        )

            if job.warnings_json:
                for w in json.loads(job.warnings_json or "[]"):
                    if str(w).strip():
                        discrepancies.append(str(w))

            latest_val = self.repo.get_latest_idp_validation_for_job(job.id)
            if latest_val:
                for fd in json.loads(latest_val.findings_json or "[]"):
                    discrepancies.append(
                        f"[{fd.get('severity')}] {fd.get('rule_code')}: {fd.get('message')}"
                    )

        if payload.trip_issue_id is not None:
            issue = self.db.query(TripIssue).filter(TripIssue.id == payload.trip_issue_id).first()
            if not issue:
                raise EntityNotFoundError(f"Không tìm thấy sự cố #{payload.trip_issue_id}.")
            entity_code = f"ISSUE-{issue.id}"
            event_parts.append(f"Sự cố loại {issue.issue_type} (trạng thái {issue.status}): {issue.description}")
            if issue.handled_by:
                parties.append(f"Người xử lý: {issue.handled_by}")
            if issue.trip:
                parties.append(f"Chuyến: {issue.trip.reference_code}")
                metrics.append(
                    IdpSummaryMetricItem(
                        label="Khối lượng chuyến (kg)",
                        value=str(issue.trip.cargo_weight_kg),
                        source_ref=f"TRIP:{issue.trip.reference_code}",
                        source_span=f"{issue.trip.cargo_weight_kg} kg",
                    )
                )

        if payload.extra_notes and payload.extra_notes.strip():
            event_parts.append(f"Ghi chú bổ sung: {payload.extra_notes.strip()}")

        det_event = " | ".join(event_parts) if event_parts else "Tóm tắt chứng từ/sự cố."
        if discrepancies:
            actions.append("Kiểm tra và đối chiếu các sai lệch/cảnh báo đã nêu với hồ sơ gốc trước khi ghi sổ.")
        else:
            actions.append("Rà soát số liệu trích xuất và xác nhận lưu ghi chú nội bộ.")

        def _fallback() -> Dict[str, Any]:
            return {"event_summary": det_event, "action_items": actions}

        gw_res = self.gateway.run_structured(
            use_case_code="IDP-04",
            system_instruction=(
                "Bạn là trợ lý tóm tắt chứng từ/sự cố vận tải. Tóm tắt trung tính, khách quan. "
                "TUYỆT ĐỐI KHÔNG suy luận trách nhiệm pháp lý, kết luận bồi thường hoặc phê duyệt phụ phí."
            ),
            user_data=det_event,
            response_schema=_GEMINI_IDP04_SCHEMA,
            fallback_fn=_fallback,
        )
        out = gw_res.output_data or _fallback()
        safe_event = self.sanitize_neutral(str(out.get("event_summary") or ""), det_event)
        raw_actions = [str(a) for a in (out.get("action_items") or [])]
        safe_actions = [
            self.sanitize_neutral(a, "Rà soát hồ sơ theo quy trình vận hành chuẩn.")
            for a in raw_actions
            if a.strip()
        ] or actions

        metric_lines = [f"{m.label}: {m.value} [Nguồn: {m.source_ref}]" for m in metrics]
        formatted_lines = [
            f"[TÓM TẮT CHỨNG TỪ / SỰ CỐ - {entity_code}]",
            f"1. Sự kiện: {safe_event}",
            "2. Bên liên quan: " + ("; ".join(parties) if parties else "Chưa nêu rõ trong tài liệu"),
            "3. Số liệu quan trọng: " + ("; ".join(metric_lines) if metric_lines else "Không có số liệu"),
            "4. Sai lệch / Cảnh báo: " + ("; ".join(discrepancies) if discrepancies else "Không ghi nhận sai lệch"),
            "5. Việc cần xử lý: " + ("; ".join(safe_actions)),
        ]
        summary_dict = {
            "event_summary": safe_event,
            "parties_involved": parties,
            "key_metrics": [m.model_dump() for m in metrics],
            "discrepancies": discrepancies,
            "action_items": safe_actions,
            "formatted_text": "\n".join(formatted_lines),
        }

        log_obj = AIInteractionLog(
            interaction_code=self.repo.generate_interaction_code(),
            use_case_code="IDP-04",
            entity_type="IDP_SUMMARY",
            entity_code=entity_code,
            model_name=gw_res.model_name,
            pipeline_version=PIPELINE_VERSION,
            used_fallback=gw_res.used_fallback,
            status=gw_res.status,
            latency_ms=gw_res.latency_ms,
            input_summary=self.gateway.minimize_pii_for_log(det_event),
            error_code=gw_res.error_code,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
        )
        self.repo.create_interaction_log(log_obj)

        row = IdpIncidentSummary(
            job_id=payload.job_id,
            trip_issue_id=payload.trip_issue_id,
            ai_interaction_id=log_obj.id,
            summary_json=json.dumps(summary_dict, ensure_ascii=False),
            status="DRAFT",
            created_by_user_id=actor_user_id,
            created_by_username=actor_username,
            version=1,
        )
        self.repo.create_idp_summary(row)
        self.db.commit()
        return self._to_response(row, provider_source="FALLBACK" if gw_res.used_fallback else "GEMINI")

    def save_internal_note(
        self,
        *,
        summary_id: int,
        payload: IdpSaveNoteInput,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: str,
    ) -> IdpSummaryResponse:
        if actor_role not in ALL_OKA_ROLES:
            raise PermissionDeniedError("Vai trò không có quyền lưu ghi chú nội bộ IDP-04.")
        if self.contains_forbidden_conclusion(payload.final_summary_text):
            raise BusinessRuleViolationError(
                "Không được ghi kết luận trách nhiệm pháp lý, bồi thường hoặc phê duyệt phụ phí vào tóm tắt tự động."
            )

        existing = self.repo.get_idp_summary_by_id(summary_id)
        if not existing:
            raise EntityNotFoundError(f"Không tìm thấy bản tóm tắt #{summary_id}.")

        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        updated = self.repo.save_idp_summary_note_with_lock(
            summary_id=summary_id,
            expected_version=payload.version,
            final_summary_text=payload.final_summary_text.strip(),
            saved_by_user_id=actor_user_id,
            saved_by_username=actor_username,
            saved_at=now_utc,
        )
        if updated is None:
            raise ConflictError("Bản tóm tắt đã được cập nhật bởi phiên khác. Vui lòng tải lại.")

        if updated.ai_interaction_id:
            orig_text = json.loads(updated.summary_json or "{}").get("formatted_text", "")
            fb_status = "ACCEPTED" if payload.final_summary_text.strip() == orig_text.strip() else "EDITED"
            self.repo.update_interaction_feedback(
                interaction_id=updated.ai_interaction_id,
                feedback_status=fb_status,
                feedback_note=None,
                actor_user_id=actor_user_id,
                feedback_at=now_utc,
            )

        self.db.commit()
        return self._to_response(updated)

    def get_latest_for_job(self, job_id: int) -> Optional[IdpSummaryResponse]:
        row = self.repo.get_latest_idp_summary_for_job(job_id)
        return self._to_response(row) if row else None

    def get_metrics(self, *, actor_role: str) -> Idp04MetricsResponse:
        if actor_role not in ("MGR", "ADM"):
            raise PermissionDeniedError("Chỉ MGR hoặc ADM mới có quyền xem thống kê IDP-04.")
        return Idp04MetricsResponse(**self.repo.get_idp04_metrics())

    def _to_response(
        self, row: IdpIncidentSummary, provider_source: str = "FALLBACK"
    ) -> IdpSummaryResponse:
        sdict = json.loads(row.summary_json or "{}")
        return IdpSummaryResponse(
            summary_id=row.id,
            job_id=row.job_id,
            trip_issue_id=row.trip_issue_id,
            event_summary=sdict.get("event_summary", ""),
            parties_involved=sdict.get("parties_involved", []),
            key_metrics=[IdpSummaryMetricItem(**m) for m in sdict.get("key_metrics", [])],
            discrepancies=sdict.get("discrepancies", []),
            action_items=sdict.get("action_items", []),
            formatted_text=sdict.get("formatted_text", ""),
            final_summary_text=row.final_summary_text,
            status=row.status,
            created_by_username=row.created_by_username,
            saved_by_username=row.saved_by_username,
            saved_at_display=self._format_hcm(row.saved_at),
            version=row.version,
            provider_source=provider_source,
            created_at_display=self._format_hcm(row.created_at),
        )
