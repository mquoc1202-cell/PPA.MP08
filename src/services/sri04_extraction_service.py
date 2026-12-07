import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from src.core.exceptions import (
    BusinessRuleViolationError,
    ConflictError,
    EntityNotFoundError,
    PermissionDeniedError,
)
from src.models.ai_interaction_log import AIFeedbackStatus, AIInteractionLog
from src.models.request_extraction import RequestExtractionResult
from src.models.request_normalization import NormalizationReviewStatus
from src.models.service_request import ServiceRequest
from src.repositories.ai_repo import AIRepository
from src.schemas.ai_sri04 import (
    ExtractedFieldItem,
    ExtractionMetricsResponse,
    ExtractionResultItem,
    FieldReviewUpdate,
)
from src.services.ai_gateway import AIGateway

logger = logging.getLogger(__name__)

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PIPELINE_VERSION = "sri04-v1.0"
CONFIDENCE_THRESHOLD = 0.65

_PHONE_RE = re.compile(r"(?<!\d)(?:\+84|0)(?:[\s.\-]?\d){8,10}(?!\d)")
_WEIGHT_NEG_RE = re.compile(r"-\d+(?:[.,]\d+)?\s*(?:kg|ký|tấn|tan)\b", re.I)
_WEIGHT_POS_RE = re.compile(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(kg|ký|tấn|tan)\b", re.I)
_TIME_DATE_RE = re.compile(r"\b(\d{1,2}[:h]\d{0,2})\s*(?:ngày\s*)?(\d{1,2}/\d{1,2}(?:/\d{2,4})?)?\b", re.I)
_DATE_ONLY_RE = re.compile(r"\b(\d{1,2}/\d{1,2}(?:/\d{2,4})?)\b")
_ROUTE_RE = re.compile(r"\btừ\s+([^,;|\n]+?)\s+(?:đến|tới|về)\s+([^,;|\n]+?)(?=\s+(?:lúc|ngày|vào|khối|nặng|sdt|sđt|liên\s*hệ)|[,;|\n]|$)", re.I)
_CONTACT_RE = re.compile(r"(?:liên\s*hệ|người\s*gửi|anh|chị)\s+([A-ZÀ-Ỹa-zà-ỹ\s]{2,30}?)(?=\s+\d|\s*[,;|\n]|$)", re.I)
_VEHICLE_RE = re.compile(r"\b(xe\s+(?:tải\s+)?\d+(?:[.,]\d+)?\s*(?:tấn|t|kg)(?:\s+(?:tự\s*lái|có\s*tài))?|xe\s+(?:tự\s*lái|có\s*tài))\b", re.I)
_QTY_UNIT_RE = re.compile(r"(-?\d+)\s*(pallet|kiện|thùng|bao|cái)\b", re.I)
_HANDOVER_LOC_RE = re.compile(r"(?:bàn\s*giao|nhận\s*xe)\s+(?:tại|ở)\s+([^,;|\n]+)", re.I)

_GEMINI_SRI04_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "fields": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "field_name": {"type": "string"},
                    "value": {"type": "string"},
                    "source_span": {"type": "string"},
                    "confidence": {"type": "number"},
                },
                "required": ["field_name", "value", "source_span", "confidence"],
            },
        }
    },
    "required": ["fields"],
}


class SRI04ExtractionService:
    """
    SRI-04: Structured Business Information Extraction (01_AI_Requirements.pdf).
    - Extracts service-specific fields with source_span, confidence, and EXTRACTED/CONFIRMED/CORRECTED status
    - Validates extracted values against Stage 1 rules (units, phone, dates, positive quantities)
    - Never auto-saves fields below confidence threshold (0.65)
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

    def _effective_text(self, req: ServiceRequest, override_text: Optional[str]) -> str:
        if override_text is not None and override_text.strip():
            return override_text.strip()
        norm = self.repo.get_latest_normalization_for_request(req.id)
        parts: List[str] = []
        if norm and norm.review_status in (
            NormalizationReviewStatus.ACCEPTED.value,
            NormalizationReviewStatus.EDITED.value,
        ):
            parts.append(norm.final_text or norm.normalized_text)
        elif req.notes and req.notes.strip():
            parts.append(req.notes.strip())
        try:
            details = json.loads(req.service_details_json or "{}")
            for k in (
                "cargo_description",
                "pickup_location",
                "dropoff_location",
                "desired_vehicle_type",
                "rental_purpose",
            ):
                val = details.get(k)
                if isinstance(val, str) and val.strip():
                    parts.append(val.strip())
        except Exception:
            pass
        return " | ".join(parts).strip()

    @staticmethod
    def deterministic_extract(text: str, service_type: str) -> List[ExtractedFieldItem]:
        """Deterministic Vietnamese regex/rule extractor with source spans and confidence."""
        fields: List[ExtractedFieldItem] = []
        src = (text or "").strip()

        # Phone
        m_phone = _PHONE_RE.search(src)
        if m_phone:
            digits = re.sub(r"\D", "", m_phone.group(0))
            if digits.startswith("84") and len(digits) >= 10:
                digits = "0" + digits[2:]
            fields.append(
                ExtractedFieldItem(
                    field_name="phone",
                    field_label="Số điện thoại",
                    value=digits,
                    source_span=m_phone.group(0),
                    confidence=0.95,
                )
            )

        # Contact name
        m_contact = _CONTACT_RE.search(src)
        if m_contact:
            fields.append(
                ExtractedFieldItem(
                    field_name="contact_name",
                    field_label="Người liên hệ",
                    value=m_contact.group(1).strip(),
                    source_span=m_contact.group(0).strip(),
                    confidence=0.82,
                )
            )

        # Time/Date expression
        m_td = _TIME_DATE_RE.search(src)
        m_d_only = _DATE_ONLY_RE.search(src)
        if m_td:
            time_span = m_td.group(0).strip()
            time_val = f"{m_td.group(1)} {m_td.group(2)}" if m_td.group(2) else m_td.group(1)
        elif m_d_only:
            time_span = m_d_only.group(0).strip()
            time_val = time_span
        else:
            time_span = None
            time_val = None

        if service_type == "FREIGHT":
            m_route = _ROUTE_RE.search(src)
            if m_route:
                fields.append(
                    ExtractedFieldItem(
                        field_name="pickup_location",
                        field_label="Điểm lấy hàng",
                        value=m_route.group(1).strip(),
                        source_span=m_route.group(0).strip(),
                        confidence=0.88,
                    )
                )
                fields.append(
                    ExtractedFieldItem(
                        field_name="dropoff_location",
                        field_label="Điểm giao hàng",
                        value=m_route.group(2).strip(),
                        source_span=m_route.group(0).strip(),
                        confidence=0.88,
                    )
                )
            if time_val:
                fields.append(
                    ExtractedFieldItem(
                        field_name="expected_pickup_time",
                        field_label="Thời gian dự kiến",
                        value=time_val,
                        source_span=time_span,
                        confidence=0.92,
                    )
                )
            m_neg_w = _WEIGHT_NEG_RE.search(src)
            m_pos_w = _WEIGHT_POS_RE.search(src)
            if m_neg_w:
                fields.append(
                    ExtractedFieldItem(
                        field_name="estimated_weight_kg",
                        field_label="Khối lượng ước tính (kg)",
                        value=m_neg_w.group(0),
                        source_span=m_neg_w.group(0),
                        confidence=0.90,
                    )
                )
            elif m_pos_w:
                num = float(m_pos_w.group(1).replace(",", "."))
                unit = m_pos_w.group(2).lower()
                kg = int(round(num * 1000)) if unit in ("tấn", "tan") else int(round(num))
                fields.append(
                    ExtractedFieldItem(
                        field_name="estimated_weight_kg",
                        field_label="Khối lượng ước tính (kg)",
                        value=str(kg),
                        source_span=m_pos_w.group(0),
                        confidence=0.95,
                    )
                )

        elif service_type == "RENTAL":
            m_veh = _VEHICLE_RE.search(src)
            if m_veh:
                fields.append(
                    ExtractedFieldItem(
                        field_name="desired_vehicle_type",
                        field_label="Loại xe / Tải trọng",
                        value=m_veh.group(0).strip(),
                        source_span=m_veh.group(0).strip(),
                        confidence=0.90,
                    )
                )
            if time_val:
                fields.append(
                    ExtractedFieldItem(
                        field_name="expected_start_time",
                        field_label="Thời gian bắt đầu thuê",
                        value=time_val,
                        source_span=time_span,
                        confidence=0.90,
                    )
                )
            m_loc = _HANDOVER_LOC_RE.search(src)
            if m_loc:
                fields.append(
                    ExtractedFieldItem(
                        field_name="handover_location",
                        field_label="Nơi bàn giao xe",
                        value=m_loc.group(1).strip(),
                        source_span=m_loc.group(0).strip(),
                        confidence=0.85,
                    )
                )

        elif service_type == "WAREHOUSE":
            m_qty = _QTY_UNIT_RE.search(src)
            if m_qty:
                fields.append(
                    ExtractedFieldItem(
                        field_name="quantity_and_unit",
                        field_label="Số lượng & Đơn vị",
                        value=f"{m_qty.group(1)} {m_qty.group(2).upper()}",
                        source_span=m_qty.group(0),
                        confidence=0.93,
                    )
                )
            if time_val:
                fields.append(
                    ExtractedFieldItem(
                        field_name="expected_inbound_time",
                        field_label="Thời gian dự kiến nhập/xuất",
                        value=time_val,
                        source_span=time_span,
                        confidence=0.90,
                    )
                )
            if re.search(r"\b(?:nối\s*chuyến|vận\s*tải\s*kèm|giao\s*đi)\b", src, re.I):
                fields.append(
                    ExtractedFieldItem(
                        field_name="needs_transport_link",
                        field_label="Nhu cầu liên kết vận tải",
                        value="Có",
                        source_span="nối vận tải",
                        confidence=0.88,
                    )
                )

        return fields

    @staticmethod
    def validate_stage1_rules(fields: List[ExtractedFieldItem]) -> Tuple[List[ExtractedFieldItem], List[str]]:
        """Apply Stage 1 validation rules and confidence threshold checks."""
        warnings: List[str] = []
        validated: List[ExtractedFieldItem] = []

        for f in fields:
            item = f.model_copy()
            if item.confidence < CONFIDENCE_THRESHOLD:
                item.needs_manual_review = True
                item.validation_warning = (
                    f"Độ tin cậy ({item.confidence:.2f}) dưới ngưỡng {CONFIDENCE_THRESHOLD}, không tự lưu."
                )
                warnings.append(f"{item.field_label}: {item.validation_warning}")

            if item.field_name == "phone" and item.value:
                if not re.fullmatch(r"0\d{9,10}", item.value.strip()):
                    item.needs_manual_review = True
                    item.validation_warning = "SĐT không đúng định dạng 10-11 số Việt Nam."
                    warnings.append(f"{item.field_label}: {item.validation_warning}")

            if item.field_name == "estimated_weight_kg" and item.value:
                m_num = re.search(r"-?\d+", item.value)
                if not m_num or int(m_num.group(0)) <= 0:
                    item.needs_manual_review = True
                    item.validation_warning = "Khối lượng phải > 0 kg theo rule Stage 1."
                    warnings.append(f"{item.field_label}: {item.validation_warning}")

            if item.field_name == "quantity_and_unit" and item.value:
                m_num = re.search(r"-?\d+", item.value)
                if not m_num or int(m_num.group(0)) <= 0:
                    item.needs_manual_review = True
                    item.validation_warning = "Số lượng hàng kho phải > 0 theo rule Stage 1."
                    warnings.append(f"{item.field_label}: {item.validation_warning}")

            validated.append(item)
        return validated, warnings

    def _to_item(
        self,
        row: RequestExtractionResult,
        *,
        request_code: str,
        log_row: Optional[AIInteractionLog],
    ) -> ExtractionResultItem:
        fields = [ExtractedFieldItem(**f) for f in json.loads(row.fields_json or "[]")]
        warnings = [str(w) for w in json.loads(row.warnings_json or "[]")]
        return ExtractionResultItem(
            id=row.id,
            request_code=request_code,
            interaction_code=log_row.interaction_code if log_row else None,
            service_type=row.service_type,
            fields=fields,
            warnings=warnings,
            review_status=row.review_status,
            review_note=row.review_note,
            reviewed_by_username=row.reviewed_by_username,
            reviewed_at_display=self._format_hcm(row.reviewed_at),
            model_name=log_row.model_name if log_row else "rule-fallback",
            pipeline_version=log_row.pipeline_version if log_row else PIPELINE_VERSION,
            used_fallback=bool(log_row.used_fallback) if log_row else True,
            latency_ms=int(log_row.latency_ms) if log_row else 0,
            version=row.version,
            created_at_display=self._format_hcm(row.created_at) or "",
        )

    def get_latest_for_request(self, request_code: str) -> Optional[ExtractionResultItem]:
        req = (
            self.db.query(ServiceRequest)
            .filter(ServiceRequest.request_code == request_code)
            .first()
        )
        if not req:
            return None
        row = self.repo.get_latest_extraction_for_request(req.id)
        if not row:
            return None
        log_row = (
            self.repo.get_interaction_by_id(row.ai_interaction_id)
            if row.ai_interaction_id
            else None
        )
        return self._to_item(row, request_code=req.request_code, log_row=log_row)

    def extract_request(
        self,
        request_code: str,
        *,
        source_text: Optional[str] = None,
        service_type_override: Optional[str] = None,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> ExtractionResultItem:
        if actor_role != "SAL":
            raise PermissionDeniedError("Chỉ nhân viên Kinh doanh (SAL) mới được trích xuất thông tin SRI-04.")

        req = (
            self.db.query(ServiceRequest)
            .filter(ServiceRequest.request_code == request_code)
            .first()
        )
        if not req:
            raise EntityNotFoundError(f"Không tìm thấy yêu cầu dịch vụ '{request_code}'.")

        svc_type = service_type_override or req.service_type
        text = self._effective_text(req, source_text)
        if not text:
            raise BusinessRuleViolationError("Không có nội dung để trích xuất SRI-04.")

        det_fields = self.deterministic_extract(text, svc_type)

        gw_res = self.gateway.run_structured(
            use_case_code="SRI-04",
            system_instruction=(
                f"Bạn là trợ lý trích xuất trường nghiệp vụ cho dịch vụ {svc_type} (SRI-04). "
                "Giữ nguyên source_span trích từ văn bản gốc và gán confidence 0.0-1.0."
            ),
            user_data=text,
            response_schema=_GEMINI_SRI04_SCHEMA,
            fallback_fn=lambda: {"fields": [f.model_dump() for f in det_fields]},
        )

        # Merge deterministic fields with any extra Gemini fields
        merged_map: Dict[str, ExtractedFieldItem] = {f.field_name: f for f in det_fields}
        if not gw_res.used_fallback:
            for raw_f in gw_res.output_data.get("fields") or []:
                if not isinstance(raw_f, dict):
                    continue
                fname = str(raw_f.get("field_name") or "").strip()
                if not fname or fname in merged_map:
                    continue
                try:
                    conf = max(0.0, min(1.0, float(raw_f.get("confidence", 0.5))))
                except (TypeError, ValueError):
                    conf = 0.5
                merged_map[fname] = ExtractedFieldItem(
                    field_name=fname,
                    field_label=fname,
                    value=str(raw_f.get("value") or "").strip() or None,
                    source_span=str(raw_f.get("source_span") or "").strip() or None,
                    confidence=conf,
                )

        validated_fields, stage1_warnings = self.validate_stage1_rules(list(merged_map.values()))

        log_row = AIInteractionLog(
            interaction_code=self.repo.generate_interaction_code(),
            use_case_code="SRI-04",
            entity_type="SERVICE_REQUEST",
            entity_code=req.request_code,
            model_name=gw_res.model_name,
            pipeline_version=PIPELINE_VERSION,
            used_fallback=gw_res.used_fallback,
            status=gw_res.status,
            latency_ms=gw_res.latency_ms,
            input_summary=self.gateway.minimize_pii_for_log(text),
            error_code=gw_res.error_code,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
        )
        self.repo.create_interaction_log(log_row)

        ext_row = RequestExtractionResult(
            service_request_id=req.id,
            ai_interaction_id=log_row.id,
            service_type=svc_type,
            fields_json=json.dumps([f.model_dump() for f in validated_fields], ensure_ascii=False),
            warnings_json=json.dumps(stage1_warnings, ensure_ascii=False),
            review_status="PENDING_REVIEW",
            version=1,
        )
        self.repo.create_extraction_result(ext_row)
        self.db.commit()
        self.db.refresh(ext_row)
        self.db.refresh(log_row)

        logger.info(
            "SRI-04 extracted %d fields for %s (%s) by %s",
            len(validated_fields),
            req.request_code,
            svc_type,
            actor_username,
        )
        return self._to_item(ext_row, request_code=req.request_code, log_row=log_row)

    def review_extraction(
        self,
        extraction_id: int,
        *,
        decision: str,
        field_updates: List[FieldReviewUpdate],
        review_note: Optional[str],
        version: int,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> ExtractionResultItem:
        if actor_role != "SAL":
            raise PermissionDeniedError("Chỉ nhân viên Kinh doanh (SAL) mới được xác nhận trường SRI-04.")

        existing = self.repo.get_extraction_by_id(extraction_id)
        if not existing:
            raise EntityNotFoundError(f"Không tìm thấy kết quả trích xuất #{extraction_id}.")
        if existing.review_status != "PENDING_REVIEW":
            raise BusinessRuleViolationError("Kết quả trích xuất này đã được rà soát trước đó.")

        fields = [ExtractedFieldItem(**f) for f in json.loads(existing.fields_json or "[]")]
        updates_by_name = {u.field_name: u for u in (field_updates or [])}

        if decision in ("CONFIRMED", "CORRECTED"):
            any_corrected = False
            for f in fields:
                upd = updates_by_name.get(f.field_name)
                if upd:
                    new_val = (upd.value or "").strip() if upd.value is not None else f.value
                    if new_val != (f.value or "") or upd.status == "CORRECTED":
                        f.value = new_val
                        f.field_status = "CORRECTED"
                        f.needs_manual_review = False
                        any_corrected = True
                    else:
                        f.field_status = "CONFIRMED"
                        f.needs_manual_review = False
                elif not f.needs_manual_review:
                    f.field_status = "CONFIRMED"
            final_decision = "CORRECTED" if (decision == "CORRECTED" or any_corrected) else "CONFIRMED"
            fb_status = AIFeedbackStatus.EDITED.value if final_decision == "CORRECTED" else AIFeedbackStatus.ACCEPTED.value
        elif decision == "REJECTED":
            final_decision = "REJECTED"
            fb_status = AIFeedbackStatus.REJECTED.value
        else:
            raise BusinessRuleViolationError("Quyết định rà soát không hợp lệ.")

        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        updated = self.repo.update_extraction_review_with_lock(
            extraction_id=extraction_id,
            expected_version=version,
            review_status=final_decision,
            fields_json=json.dumps([f.model_dump() for f in fields], ensure_ascii=False),
            review_note=(review_note or "").strip() or None,
            reviewed_by_user_id=actor_user_id,
            reviewed_by_username=actor_username,
            reviewed_at=now_utc,
        )
        if updated is None:
            raise ConflictError("Kết quả trích xuất vừa được cập nhật bởi thao tác khác, vui lòng tải lại.")

        log_row = (
            self.repo.get_interaction_by_id(updated.ai_interaction_id)
            if updated.ai_interaction_id
            else None
        )
        if log_row:
            log_row.feedback_status = fb_status
            log_row.feedback_note = (review_note or "").strip() or None
            log_row.reviewed_at = now_utc

        req = (
            self.db.query(ServiceRequest)
            .filter(ServiceRequest.id == updated.service_request_id)
            .one()
        )
        self.db.commit()
        self.db.refresh(updated)
        return self._to_item(updated, request_code=req.request_code, log_row=log_row)

    def get_metrics(self, *, actor_role: Optional[str]) -> ExtractionMetricsResponse:
        if actor_role not in ("MGR", "ADM"):
            raise PermissionDeniedError("Chỉ Quản lý (MGR) hoặc Quản trị (ADM) mới được xem thống kê SRI-04.")
        return ExtractionMetricsResponse(**self.repo.get_sri04_metrics())
