import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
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
from src.models.request_clarification_draft import RequestClarificationDraft
from src.models.service_request import ServiceRequest
from src.models.service_request_clarification import ServiceRequestClarification
from src.repositories.ai_repo import AIRepository
from src.schemas.ai_sri05 import (
    ClarificationDraftResponse,
    ClarificationMetricsResponse,
    ClarificationQuestionItem,
    ClarificationReviewInput,
    HandoverSummaryItem,
)
from src.services.ai_gateway import AIGateway

logger = logging.getLogger(__name__)

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PIPELINE_VERSION = "sri05-v1.0"

REQUIRED_FIELDS_BY_SERVICE: Dict[str, List[Tuple[str, str, str]]] = {
    "FREIGHT": [
        ("pickup_location", "Điểm lấy hàng", "Quý khách vui lòng cho biết địa chỉ lấy hàng cụ thể?"),
        ("dropoff_location", "Điểm giao hàng", "Quý khách vui lòng cho biết địa chỉ giao hàng cụ thể?"),
        ("expected_pickup_time", "Thời gian lấy hàng dự kiến", "Quý khách dự kiến thời gian lấy hàng khi nào?"),
        ("cargo_description", "Loại hàng / Mô tả hàng hóa", "Quý khách vui lòng mô tả loại hàng hóa cần vận chuyển?"),
        ("estimated_weight_kg", "Khối lượng ước tính (kg)", "Khối lượng hàng hóa ước tính khoảng bao nhiêu kg/tấn?"),
        ("phone", "Số điện thoại liên hệ", "Quý khách vui lòng cung cấp số điện thoại liên hệ trực tiếp?"),
    ],
    "RENTAL": [
        ("desired_vehicle_type", "Loại xe / Tải trọng", "Quý khách cần thuê loại xe hoặc tải trọng bao nhiêu tấn?"),
        ("expected_start_time", "Thời gian bắt đầu thuê", "Quý khách dự kiến bắt đầu nhận xe thuê vào thời điểm nào?"),
        ("handover_location", "Nơi bàn giao xe", "Quý khách muốn nhận bàn giao xe tại địa điểm nào?"),
        ("phone", "Số điện thoại liên hệ", "Quý khách vui lòng cung cấp số điện thoại liên hệ trực tiếp?"),
    ],
    "WAREHOUSE": [
        ("cargo_description", "Loại hàng lưu kho", "Quý khách vui lòng cho biết loại hàng hóa cần gửi kho?"),
        ("quantity_and_unit", "Số lượng & Đơn vị", "Số lượng hàng hóa và đơn vị tính (pallet/kiện/thùng) là bao nhiêu?"),
        ("expected_inbound_time", "Thời gian dự kiến nhập/xuất", "Quý khách dự kiến thời gian nhập/xuất kho khi nào?"),
        ("phone", "Số điện thoại liên hệ", "Quý khách vui lòng cung cấp số điện thoại liên hệ trực tiếp?"),
    ],
    "UNKNOWN": [
        ("service_type", "Loại dịch vụ", "Quý khách đang có nhu cầu Vận tải, Thuê xe hay Lưu kho?"),
        ("phone", "Số điện thoại liên hệ", "Quý khách vui lòng cung cấp số điện thoại để nhân viên liên hệ tư vấn?"),
    ],
}

_NO_COMMITMENT_PATTERNS = [
    re.compile(r"giá\s*(?:cước\s*)?(?:là|khoảng|chỉ)?\s*\d[\d.,]*\s*(?:k|tr|triệu|đ|vnd|vnđ)?", re.I),
    re.compile(r"chắc\s*chắn\s*(?:có\s*xe|phục\s*vụ|giao\s*đúng)", re.I),
    re.compile(r"cam\s*kết\s*(?:giá|có\s*xe|lịch\s*xe|giao\s*đúng|phục\s*vụ)", re.I),
    re.compile(r"đảm\s*bảo\s*(?:có\s*xe|xe\s*sẵn\s*sàng|đúng\s*giờ)", re.I),
    re.compile(r"miễn\s*phí\s*(?:hoàn\s*toàn|bốc\s*xếp|phụ\s*phí)", re.I),
]

_GEMINI_SRI05_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "questions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "field_name": {"type": "string"},
                    "question": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": ["field_name", "question", "reason"],
            },
        },
        "need_summary": {"type": "string"},
    },
    "required": ["questions", "need_summary"],
}


class SRI05ClarificationService:
    """
    SRI-05: Clarification Questions & Handover Summary (01_AI_Requirements.pdf).
    - Compares known/confirmed fields against service-specific required fields
    - Generates concise questions only for missing or conflicting fields
    - Never repeats already-confirmed fields and blocks unfounded price/schedule commitments
    - Builds 5-part handover summary for SAL edit/copy/review (never auto-sends externally)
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
    def contains_unfounded_commitment(text: str) -> bool:
        return any(p.search(text or "") for p in _NO_COMMITMENT_PATTERNS)

    @classmethod
    def sanitize_no_commitment(cls, text: str, fallback: str = "") -> str:
        if not text:
            return fallback
        if cls.contains_unfounded_commitment(text):
            return fallback or "Vui lòng cung cấp thêm thông tin để nhân viên kinh doanh kiểm tra và phản hồi chính xác."
        return text.strip()

    def _collect_context(
        self, req: ServiceRequest, override_notes: Optional[str] = None
    ) -> Tuple[str, Dict[str, str], List[str], Optional[str]]:
        """
        Collect effective service_type, confirmed/known field map, conflict warnings, and deadline.
        """
        known: Dict[str, str] = {}
        conflicts: List[str] = []

        service_type = (req.service_type or "UNKNOWN").upper()
        if service_type not in ("FREIGHT", "RENTAL", "WAREHOUSE"):
            cls_res = self.repo.get_latest_classification_for_request(req.id)
            if cls_res:
                cand = (cls_res.final_service_type or cls_res.proposed_service_type or "").upper()
                if cand in ("FREIGHT", "RENTAL", "WAREHOUSE"):
                    service_type = cand
                else:
                    service_type = "UNKNOWN"
            else:
                service_type = "UNKNOWN"

        phone_val = (req.phone_normalized or req.phone_raw or "").strip()
        if phone_val:
            known["phone"] = phone_val
        if req.contact_name and req.contact_name.strip():
            known["contact_name"] = req.contact_name.strip()

        deadline: Optional[str] = None
        try:
            details = json.loads(req.service_details_json or "{}")
            if isinstance(details, dict):
                for k, v in details.items():
                    if v is not None and str(v).strip():
                        known[k] = str(v).strip()
                deadline = (
                    details.get("expected_pickup_time")
                    or details.get("expected_start_time")
                    or details.get("expected_inbound_time")
                )
                if deadline is not None:
                    deadline = str(deadline).strip() or None
        except Exception:
            pass

        # Pull confirmed / high-confidence fields & warnings from SRI-04
        ext = self.repo.get_latest_extraction_for_request(req.id)
        if ext:
            try:
                for item in json.loads(ext.fields_json or "[]"):
                    fname = item.get("field_name")
                    val = item.get("value")
                    fstatus = item.get("field_status", "EXTRACTED")
                    conf = float(item.get("confidence", 0.0) or 0.0)
                    needs_rev = bool(item.get("needs_manual_review", False))
                    if fname and val and str(val).strip():
                        if fstatus in ("CONFIRMED", "CORRECTED") or (
                            fstatus == "EXTRACTED" and conf >= 0.65 and not needs_rev
                        ):
                            known[fname] = str(val).strip()
            except Exception:
                pass
            try:
                for w in json.loads(ext.warnings_json or "[]"):
                    if isinstance(w, str) and w.strip() and w.strip() not in conflicts:
                        conflicts.append(w.strip())
            except Exception:
                pass

        # Pull manual SAL-02 clarifications if present
        manual_clars = (
            self.db.query(ServiceRequestClarification)
            .filter(ServiceRequestClarification.service_request_id == req.id)
            .all()
        )
        for mc in manual_clars:
            if mc.supplemental_details_json:
                try:
                    supp = json.loads(mc.supplemental_details_json)
                    if isinstance(supp, dict):
                        for k, v in supp.items():
                            if v is not None and str(v).strip():
                                known[k] = str(v).strip()
                except Exception:
                    pass

        if override_notes and override_notes.strip():
            known.setdefault("notes_context", override_notes.strip())

        self._detect_inline_conflicts(
            known=known,
            notes_text=" ".join(filter(None, [req.notes, override_notes])),
            conflicts=conflicts,
        )

        return service_type, known, conflicts, deadline

    @staticmethod
    def _detect_inline_conflicts(
        *,
        known: Dict[str, str],
        notes_text: str,
        conflicts: List[str],
    ) -> None:
        """Detect invalid phone format and weight mismatch between notes and form fields."""
        phone_val = known.get("phone", "").strip()
        if phone_val:
            digits = re.sub(r"[\s.\-()]+", "", phone_val)
            if digits.startswith("+84"):
                digits = "0" + digits[3:]
            if not re.fullmatch(r"0\d{9,10}", digits):
                msg = f"Số điện thoại '{phone_val}' không đúng định dạng 10-11 chữ số Việt Nam."
                if msg not in conflicts:
                    conflicts.append(msg)

        weight_raw = known.get("estimated_weight_kg", "").strip()
        if weight_raw and notes_text.strip():
            try:
                form_kg = float(weight_raw.replace(",", "."))
            except ValueError:
                form_kg = None
            if form_kg is not None and form_kg > 0:
                ton_match = re.search(
                    r"(\d+(?:[.,]\d+)?)\s*(?:tấn|tan)\b", notes_text, re.I
                )
                kg_match = re.search(r"(\d+(?:[.,]\d+)?)\s*kg\b", notes_text, re.I)
                note_kg: Optional[float] = None
                note_desc = ""
                if ton_match:
                    val = float(ton_match.group(1).replace(",", "."))
                    note_kg = val * 1000.0
                    note_desc = f"{ton_match.group(1)} tấn (~{int(note_kg) if note_kg.is_integer() else note_kg} kg)"
                elif kg_match:
                    val = float(kg_match.group(1).replace(",", "."))
                    note_kg = val
                    note_desc = f"{kg_match.group(1)} kg"
                if note_kg is not None and abs(note_kg - form_kg) > max(1.0, form_kg * 0.05):
                    msg = (
                        f"Khối lượng trong ghi chú ({note_desc}) mâu thuẫn với "
                        f"khối lượng trên hồ sơ ({weight_raw} kg)."
                    )
                    if msg not in conflicts:
                        conflicts.append(msg)

    @classmethod
    def deterministic_generate(
        cls,
        *,
        request_code: str,
        service_type: str,
        known_fields: Dict[str, str],
        conflicts: List[str],
        deadline: Optional[str],
    ) -> Tuple[List[str], List[ClarificationQuestionItem], HandoverSummaryItem]:
        """
        Deterministic missing-field detector, question generator, and 5-part handover summary.
        """
        spec_list = REQUIRED_FIELDS_BY_SERVICE.get(
            service_type, REQUIRED_FIELDS_BY_SERVICE["UNKNOWN"]
        )
        missing_fields: List[str] = []
        questions: List[ClarificationQuestionItem] = []
        unclear_items: List[str] = []

        for fname, label, default_q in spec_list:
            if fname == "service_type" and service_type in ("FREIGHT", "RENTAL", "WAREHOUSE"):
                continue
            val = known_fields.get(fname)
            if not val or not str(val).strip():
                missing_fields.append(fname)
                unclear_items.append(f"Thiếu: {label}")
                questions.append(
                    ClarificationQuestionItem(
                        field_name=fname,
                        question=cls.sanitize_no_commitment(default_q, default_q),
                        reason=f"Thiếu thông tin bắt buộc ({label})",
                    )
                )

        for idx, c in enumerate(conflicts, start=1):
            unclear_items.append(f"Mâu thuẫn/Cảnh báo: {c}")
            questions.append(
                ClarificationQuestionItem(
                    field_name=f"conflict_{idx}",
                    question=cls.sanitize_no_commitment(
                        f"Quý khách vui lòng xác nhận lại thông tin chưa rõ: {c}?",
                        "Quý khách vui lòng xác nhận lại thông tin có dấu hiệu mâu thuẫn trên hồ sơ?",
                    ),
                    reason=f"Cảnh báo dữ liệu: {c}",
                )
            )

        # Build confirmed_data display lines
        label_map = {
            fname: label
            for svc_list in REQUIRED_FIELDS_BY_SERVICE.values()
            for fname, label, _ in svc_list
        }
        label_map["contact_name"] = "Người liên hệ"
        confirmed_data: List[str] = []
        for k, v in known_fields.items():
            if k == "notes_context":
                continue
            lbl = label_map.get(k, k)
            confirmed_data.append(f"{lbl}: {v}")

        svc_desc = {
            "FREIGHT": "Yêu cầu vận chuyển hàng hóa (FREIGHT)",
            "RENTAL": "Yêu cầu thuê xe vận tải (RENTAL)",
            "WAREHOUSE": "Yêu cầu dịch vụ kho bãi (WAREHOUSE)",
            "UNKNOWN": "Yêu cầu dịch vụ chưa xác định loại hình",
        }.get(service_type, f"Yêu cầu dịch vụ ({service_type})")

        formatted_lines = [
            f"[TÓM TẮT BÀN GIAO - {request_code}]",
            f"1. Nhu cầu: {svc_desc}",
            "2. Dữ liệu đã xác nhận: " + ("; ".join(confirmed_data) if confirmed_data else "Chưa có"),
            "3. Phần chưa rõ / cần làm rõ: " + ("; ".join(unclear_items) if unclear_items else "Đã đủ thông tin bắt buộc"),
            f"4. Deadline dự kiến: {deadline or 'Chưa xác định'}",
            f"5. Hồ sơ liên kết: {request_code} (/sales/requests/{request_code})",
        ]
        summary = HandoverSummaryItem(
            need_summary=svc_desc,
            confirmed_data=confirmed_data,
            unclear_items=unclear_items,
            deadline=deadline,
            reference_code=request_code,
            formatted_text="\n".join(formatted_lines),
        )
        return missing_fields, questions, summary

    def _to_response(
        self,
        draft: RequestClarificationDraft,
        request_code: str,
        provider_source: str = "FALLBACK",
    ) -> ClarificationDraftResponse:
        questions_raw = json.loads(draft.questions_json or "[]")
        questions = [ClarificationQuestionItem(**q) for q in questions_raw]
        summary_raw = json.loads(draft.handover_summary_json or "{}")
        summary = HandoverSummaryItem(**summary_raw)
        final_q = (
            json.loads(draft.final_questions_json)
            if draft.final_questions_json is not None
            else None
        )
        return ClarificationDraftResponse(
            draft_id=draft.id,
            request_code=request_code,
            service_type=draft.service_type,
            missing_fields=json.loads(draft.missing_fields_json or "[]"),
            conflict_items=json.loads(draft.conflict_items_json or "[]"),
            questions=questions,
            handover_summary=summary,
            final_questions=final_q,
            final_handover_summary=draft.final_handover_summary,
            review_status=draft.review_status,
            usefulness_rating=draft.usefulness_rating,
            review_note=draft.review_note,
            reviewed_by_username=draft.reviewed_by_username,
            reviewed_at_display=self._format_hcm(draft.reviewed_at),
            version=draft.version,
            provider_source=provider_source,
            ai_interaction_id=draft.ai_interaction_id,
            created_at_display=self._format_hcm(draft.created_at),
        )

    def get_latest_for_request(
        self, service_request_id: int, request_code: str
    ) -> Optional[ClarificationDraftResponse]:
        draft = self.repo.get_latest_clarification_draft_for_request(service_request_id)
        if not draft:
            return None
        provider_src = "FALLBACK"
        if draft.ai_interaction_id:
            log = self.repo.get_interaction_by_id(draft.ai_interaction_id)
            if log and not log.used_fallback:
                provider_src = "GEMINI"
        return self._to_response(draft, request_code, provider_source=provider_src)

    def get_latest_by_request_code(
        self, request_code: str
    ) -> Optional[ClarificationDraftResponse]:
        req = (
            self.db.query(ServiceRequest)
            .filter(ServiceRequest.request_code == request_code)
            .first()
        )
        if not req:
            return None
        return self.get_latest_for_request(req.id, req.request_code)

    def generate_clarification(
        self,
        *,
        request_code: str,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: str,
        override_notes: Optional[str] = None,
    ) -> ClarificationDraftResponse:
        if actor_role != "SAL":
            raise PermissionDeniedError("Chỉ nhân viên kinh doanh (SAL) mới có quyền sinh câu hỏi làm rõ.")
        if not settings.SRI05_ENABLED:
            raise BusinessRuleViolationError("Tính năng AI SRI-05 hiện đang tạm tắt (SRI05_ENABLED=false).")

        req = (
            self.db.query(ServiceRequest)
            .filter(ServiceRequest.request_code == request_code)
            .first()
        )
        if not req:
            raise EntityNotFoundError(f"Không tìm thấy yêu cầu {request_code}.")

        service_type, known, conflicts, deadline = self._collect_context(req, override_notes)
        missing_fields, det_questions, det_summary = self.deterministic_generate(
            request_code=req.request_code,
            service_type=service_type,
            known_fields=known,
            conflicts=conflicts,
            deadline=deadline,
        )

        def _fallback() -> Dict[str, Any]:
            return {
                "questions": [q.model_dump() for q in det_questions],
                "need_summary": det_summary.need_summary,
            }

        system_instruction = (
            "Bạn là trợ lý kinh doanh vận tải. Chỉ sinh câu hỏi làm rõ tiếng Việt ngắn gọn "
            "cho các trường còn thiếu hoặc mâu thuẫn được liệt kê. "
            "TUYỆT ĐỐI KHÔNG hỏi lại dữ liệu đã xác nhận. "
            "TUYỆT ĐỐI KHÔNG hứa giá cước, lịch xe hay khẳng định khả năng phục vụ."
        )
        user_payload = json.dumps(
            {
                "service_type": service_type,
                "confirmed_fields": list(known.keys()),
                "missing_fields": missing_fields,
                "conflicts": conflicts,
            },
            ensure_ascii=False,
        )
        gw_res = self.gateway.run_structured(
            use_case_code="SRI-05",
            system_instruction=system_instruction,
            user_data=user_payload,
            response_schema=_GEMINI_SRI05_SCHEMA,
            fallback_fn=_fallback,
        )

        # Enforce guardrails: only missing/conflict fields, no repeated confirmed fields, no commitment
        allowed_fields = set(missing_fields) | {
            f"conflict_{i}" for i in range(1, len(conflicts) + 1)
        }
        det_by_field = {q.field_name: q for q in det_questions}
        final_questions: List[ClarificationQuestionItem] = []
        seen_fields = set()

        for q in (gw_res.output_data.get("questions") or []):
            fname = q.get("field_name")
            if fname in allowed_fields and fname not in seen_fields:
                fallback_q = det_by_field[fname].question if fname in det_by_field else ""
                safe_q = self.sanitize_no_commitment(str(q.get("question", "")), fallback_q)
                safe_reason = str(q.get("reason", "")) or (
                    det_by_field[fname].reason if fname in det_by_field else ""
                )
                final_questions.append(
                    ClarificationQuestionItem(
                        field_name=fname, question=safe_q, reason=safe_reason
                    )
                )
                seen_fields.add(fname)

        # Ensure every missing/conflict field is covered (100% coverage guarantee)
        for q in det_questions:
            if q.field_name not in seen_fields:
                final_questions.append(q)
                seen_fields.add(q.field_name)

        safe_need = self.sanitize_no_commitment(
            str(gw_res.output_data.get("need_summary", "")), det_summary.need_summary
        )
        det_summary.need_summary = safe_need

        log_obj = AIInteractionLog(
            interaction_code=self.repo.generate_interaction_code(),
            use_case_code="SRI-05",
            entity_type="SERVICE_REQUEST",
            entity_code=req.request_code,
            model_name=gw_res.model_name,
            pipeline_version=PIPELINE_VERSION,
            used_fallback=gw_res.used_fallback,
            status=gw_res.status,
            latency_ms=gw_res.latency_ms,
            input_summary=self.gateway.minimize_pii_for_log(user_payload),
            error_code=gw_res.error_code,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
        )
        self.repo.create_interaction_log(log_obj)

        draft = RequestClarificationDraft(
            service_request_id=req.id,
            ai_interaction_id=log_obj.id,
            service_type=service_type,
            missing_fields_json=json.dumps(missing_fields, ensure_ascii=False),
            conflict_items_json=json.dumps(conflicts, ensure_ascii=False),
            questions_json=json.dumps(
                [q.model_dump() for q in final_questions], ensure_ascii=False
            ),
            handover_summary_json=json.dumps(
                det_summary.model_dump(), ensure_ascii=False
            ),
            review_status="DRAFT",
            version=1,
        )
        self.repo.create_clarification_draft(draft)
        self.db.commit()

        provider_src = "FALLBACK" if gw_res.used_fallback else "GEMINI"
        return self._to_response(draft, req.request_code, provider_source=provider_src)

    def review_clarification(
        self,
        *,
        draft_id: int,
        payload: ClarificationReviewInput,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: str,
    ) -> ClarificationDraftResponse:
        if actor_role != "SAL":
            raise PermissionDeniedError("Chỉ nhân viên kinh doanh (SAL) mới có quyền rà soát câu hỏi làm rõ.")

        existing = self.repo.get_clarification_draft_by_id(draft_id)
        if not existing:
            raise EntityNotFoundError(f"Không tìm thấy bản nháp SRI-05 #{draft_id}.")

        req = (
            self.db.query(ServiceRequest)
            .filter(ServiceRequest.id == existing.service_request_id)
            .first()
        )
        req_code = req.request_code if req else f"REQ-{existing.service_request_id}"

        if payload.final_questions is not None:
            for q_text in payload.final_questions:
                if self.contains_unfounded_commitment(q_text):
                    raise BusinessRuleViolationError(
                        "Câu hỏi không được chứa cam kết giá cước, lịch xe hoặc khả năng phục vụ khi chưa xác nhận."
                    )
        if payload.final_handover_summary and self.contains_unfounded_commitment(
            payload.final_handover_summary
        ):
            raise BusinessRuleViolationError(
                "Bản tóm tắt không được chứa cam kết giá cước, lịch xe hoặc khả năng phục vụ khi chưa xác nhận."
            )

        final_q_json = (
            json.dumps(payload.final_questions, ensure_ascii=False)
            if payload.final_questions is not None
            else existing.final_questions_json
        )
        final_summary_text = (
            payload.final_handover_summary.strip()
            if payload.final_handover_summary is not None
            else existing.final_handover_summary
        )

        now_utc = datetime.now(timezone.utc)
        updated = self.repo.update_clarification_review_with_lock(
            draft_id=draft_id,
            expected_version=payload.version,
            review_status=payload.action,
            final_questions_json=final_q_json,
            final_handover_summary=final_summary_text,
            usefulness_rating=payload.usefulness_rating,
            review_note=payload.review_note,
            reviewed_by_user_id=actor_user_id,
            reviewed_by_username=actor_username,
            reviewed_at=now_utc,
        )
        if updated is None:
            raise ConflictError(
                "Bản nháp SRI-05 đã được cập nhật bởi phiên khác. Vui lòng tải lại trang."
            )

        if updated.ai_interaction_id:
            self.repo.update_interaction_feedback(
                interaction_id=updated.ai_interaction_id,
                feedback_status=payload.action,
                feedback_note=payload.review_note,
                actor_user_id=actor_user_id,
                feedback_at=now_utc,
            )

        self.db.commit()
        return self._to_response(updated, req_code)

    def get_metrics(self, *, actor_role: str) -> ClarificationMetricsResponse:
        if actor_role not in ("MGR", "ADM"):
            raise PermissionDeniedError("Chỉ MGR hoặc ADM mới có quyền xem thống kê chất lượng SRI-05.")
        data = self.repo.get_sri05_metrics()
        return ClarificationMetricsResponse(**data)
