import difflib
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
from src.models.ai_interaction_log import AIExecutionStatus, AIInteractionLog
from src.models.request_normalization import (
    NormalizationReviewStatus,
    RequestNormalizationResult,
)
from src.models.service_request import ServiceRequest
from src.repositories.ai_repo import AIRepository
from src.schemas.ai_sri01 import (
    AIInteractionLogItem,
    NormalizationChangeItem,
    NormalizationResultItem,
)
from src.services.ai_gateway import AIGateway

logger = logging.getLogger(__name__)

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PIPELINE_VERSION = "sri01-v1.0"

_PHONE_RE = re.compile(r"(?<!\d)(?:\+84|0)(?:[\s.\-]?\d){8,10}(?!\d)")
_RANGE_WEIGHT_RE = re.compile(r"\b\d+(?:[.,]\d+)?\s*[-–~]\s*\d+(?:[.,]\d+)?\s*(?:tấn|tan|kg|ký)\b", re.IGNORECASE)
_TON_RE = re.compile(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(?:tấn|tan)\b", re.IGNORECASE)
_KG_RE = re.compile(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(?:kg|ký)\b", re.IGNORECASE)
_TIME_H_RE = re.compile(r"\b(\d{1,2})h(\d{2})?\b", re.IGNORECASE)
_DATE_DM_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b")
_AMBIGUOUS_PHRASES = [
    (re.compile(r"\b(?:khoảng|tầm|ước\s*chừng)\b", re.IGNORECASE), "Phát hiện từ chỉ ước lượng ('khoảng/tầm'), cần xác nhận lại số liệu cụ thể với khách."),
    (re.compile(r"\b(?:sáng\s+mai|chiều\s+mai|tối\s+mai|trong\s+ngày)\b(?!\s*\d{1,2}[:h])", re.IGNORECASE), "Thời gian chưa nêu giờ cụ thể ('sáng/chiều mai'), giữ nguyên để SAL xác nhận."),
]

_CODE_RE = re.compile(r"\b(?:REQ|ORD|QUO|LOT|TRP|RNT|GRN|GIN|PAY)-\d{8}-[A-Z0-9]{4,8}\b")
_PLATE_RE = re.compile(r"\b\d{2}[A-Z]{1,2}-?\d{3}\.?\d{2}\b")
_MONEY_RE = re.compile(r"\b\d[\d.,]*\s*(?:đồng|dong|vnd|đ|tr|triệu|trieu)\b", re.IGNORECASE)

_GEMINI_SRI01_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "normalized_text": {"type": "string"},
        "warnings": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["normalized_text", "warnings"],
}


class SRI01NormalizationService:
    """
    SRI-01: Vietnamese Service Request Content Normalization (01_AI_Requirements.pdf).
    - Never overwrites original ServiceRequest text
    - Normalizes whitespace, VN phones, kg/tấn units, and date/time formats
    - Preserves codes, plates, money, and uncertain addresses untouched
    - Emits ambiguity & integrity warnings and enforces A1 human review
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
    def _build_default_source_text(req: ServiceRequest) -> str:
        parts: List[str] = []
        if req.notes and req.notes.strip():
            parts.append(req.notes.strip())
        try:
            details = json.loads(req.service_details_json or "{}")
            for k in ("cargo_description", "pickup_location", "dropoff_location", "rental_purpose", "desired_vehicle_type"):
                val = details.get(k)
                if isinstance(val, str) and val.strip():
                    parts.append(val.strip())
        except Exception:
            pass
        return " | ".join(parts)

    @staticmethod
    def deterministic_normalize(raw_text: str) -> Tuple[str, List[str]]:
        """
        Deterministic Vietnamese rule normalizer (safe offline fallback).
        Returns (normalized_text, warnings).
        """
        warnings: List[str] = []
        text = " ".join((raw_text or "").strip().split())

        # Check ambiguity phrases before normalizing
        if _RANGE_WEIGHT_RE.search(text):
            warnings.append("Phát hiện khoảng khối lượng ước lượng (ví dụ '2-3 tấn'); giữ nguyên đoạn gốc để SAL làm rõ.")
        for pat, msg in _AMBIGUOUS_PHRASES:
            if pat.search(text) and msg not in warnings:
                warnings.append(msg)

        # Normalize phone numbers (+84 / spaces / dots -> 0xxxxxxxxx)
        def _norm_phone(m: re.Match) -> str:
            digits = re.sub(r"\D", "", m.group(0))
            if digits.startswith("84") and len(digits) >= 10:
                digits = "0" + digits[2:]
            return digits

        text = _PHONE_RE.sub(_norm_phone, text)

        # Protect range weights while normalizing unambiguous single ton/kg values
        placeholders: Dict[str, str] = {}

        def _protect_range(m: re.Match) -> str:
            key = f"__RNG_{len(placeholders)}__"
            placeholders[key] = m.group(0)
            return key

        text = _RANGE_WEIGHT_RE.sub(_protect_range, text)

        def _ton_to_kg(m: re.Match) -> str:
            num_str = m.group(1).replace(",", ".")
            try:
                kg_val = float(num_str) * 1000
                if kg_val.is_integer():
                    return f"{int(kg_val)} kg"
                return f"{kg_val:.1f} kg"
            except ValueError:
                return m.group(0)

        text = _TON_RE.sub(_ton_to_kg, text)
        text = _KG_RE.sub(lambda m: f"{m.group(1).replace(',', '.')} kg", text)

        for key, orig in placeholders.items():
            text = text.replace(key, orig)

        # Normalize time expressions like 8h30 -> 08:30, 8h -> 08:00
        def _norm_time(m: re.Match) -> str:
            hh = int(m.group(1))
            mm = int(m.group(2) or "0")
            if 0 <= hh <= 23 and 0 <= mm <= 59:
                return f"{hh:02d}:{mm:02d}"
            return m.group(0)

        text = _TIME_H_RE.sub(_norm_time, text)

        # Normalize short dates 5/12 -> 05/12
        def _norm_date(m: re.Match) -> str:
            dd, mm, yy = int(m.group(1)), int(m.group(2)), m.group(3)
            if 1 <= dd <= 31 and 1 <= mm <= 12:
                return f"{dd:02d}/{mm:02d}" + (f"/{yy}" if yy else "")
            return m.group(0)

        text = _DATE_DM_RE.sub(_norm_date, text)
        return text, warnings

    @staticmethod
    def _normalize_money_token(raw: str) -> str:
        """Fold unaccented Vietnamese currency words so accent restoration preserves money identity."""
        s = " ".join((raw or "").strip().lower().split())
        s = re.sub(r"^(\d[\d.,]*)\s*(.+)$", r"\1 \2", s)
        s = re.sub(r"\btrieu\b", "triệu", s)
        s = re.sub(r"\bdong\b", "đồng", s)
        return s

    @classmethod
    def _extract_critical_tokens(cls, text: str) -> Dict[str, List[str]]:
        phones = [re.sub(r"\D", "", m.group(0)) for m in _PHONE_RE.finditer(text or "")]
        phones = [("0" + p[2:] if p.startswith("84") and len(p) >= 10 else p) for p in phones]
        return {
            "codes": sorted(_CODE_RE.findall(text or "")),
            "plates": sorted(_PLATE_RE.findall(text or "")),
            "phones": sorted(set(phones)),
            "money": sorted(cls._normalize_money_token(m.group(0)) for m in _MONEY_RE.finditer(text or "")),
        }

    @classmethod
    def validate_integrity(
        cls, original_text: str, candidate_text: str, rule_fallback_text: str
    ) -> Tuple[str, List[str]]:
        """
        Ensure LLM output never mutates or drops critical identifiers (codes, plates, phones, money).
        Reverts to deterministic rule_fallback_text if an unauthorized mutation is detected.
        """
        orig_tokens = cls._extract_critical_tokens(original_text)
        cand_tokens = cls._extract_critical_tokens(candidate_text)
        extra_warnings: List[str] = []
        for k in ("codes", "plates", "phones", "money"):
            if orig_tokens[k] != cand_tokens[k]:
                extra_warnings.append(
                    f"Hậu kiểm toàn vẹn: phát hiện thay đổi bất thường ở nhóm '{k}', đã hoàn nguyên về bản rule an toàn."
                )
                return rule_fallback_text, extra_warnings
        return candidate_text, extra_warnings

    @staticmethod
    def compute_changes(original_text: str, normalized_text: str) -> List[NormalizationChangeItem]:
        orig_words = (original_text or "").split()
        norm_words = (normalized_text or "").split()
        sm = difflib.SequenceMatcher(None, orig_words, norm_words)
        changes: List[NormalizationChangeItem] = []
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                continue
            before = " ".join(orig_words[i1:i2])
            after = " ".join(norm_words[j1:j2])
            if before != after:
                changes.append(NormalizationChangeItem(before=before, after=after, category=tag.upper()))
        return changes

    def _to_item(
        self,
        row: RequestNormalizationResult,
        *,
        request_code: str,
        log_row: Optional[AIInteractionLog],
    ) -> NormalizationResultItem:
        changes_raw = json.loads(row.changes_json or "[]")
        warnings_raw = json.loads(row.warnings_json or "[]")
        return NormalizationResultItem(
            id=row.id,
            request_code=request_code,
            interaction_code=log_row.interaction_code if log_row else None,
            original_text=row.original_text,
            normalized_text=row.normalized_text,
            changes=[NormalizationChangeItem(**c) for c in changes_raw],
            warnings=[str(w) for w in warnings_raw],
            review_status=row.review_status,
            final_text=row.final_text,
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

    def get_latest_for_request(self, request_code: str) -> Optional[NormalizationResultItem]:
        req = (
            self.db.query(ServiceRequest)
            .filter(ServiceRequest.request_code == request_code)
            .first()
        )
        if not req:
            return None
        row = self.repo.get_latest_normalization_for_request(req.id)
        if not row:
            return None
        log_row = (
            self.repo.get_interaction_by_id(row.ai_interaction_id)
            if row.ai_interaction_id
            else None
        )
        return self._to_item(row, request_code=req.request_code, log_row=log_row)

    def normalize_request(
        self,
        request_code: str,
        *,
        source_text: Optional[str] = None,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> NormalizationResultItem:
        if actor_role != "SAL":
            raise PermissionDeniedError("Chỉ nhân viên Kinh doanh (SAL) mới được chạy chuẩn hóa SRI-01.")

        req = (
            self.db.query(ServiceRequest)
            .filter(ServiceRequest.request_code == request_code)
            .first()
        )
        if not req:
            raise EntityNotFoundError(f"Không tìm thấy yêu cầu dịch vụ '{request_code}'.")

        raw_text = (source_text if source_text is not None else self._build_default_source_text(req)).strip()
        if not raw_text:
            raise BusinessRuleViolationError("Nội dung cần chuẩn hóa không được để trống.")
        if len(raw_text) > 4000:
            raise BusinessRuleViolationError("Nội dung cần chuẩn hóa vượt quá giới hạn 4000 ký tự.")

        rule_text, rule_warnings = self.deterministic_normalize(raw_text)

        gw_res = self.gateway.run_structured(
            use_case_code="SRI-01",
            system_instruction=(
                "Bạn là trợ lý chuẩn hóa văn bản yêu cầu vận tải tiếng Việt (SRI-01). "
                "Hãy phục hồi dấu tiếng Việt và sửa viết tắt rõ nghĩa nếu cần, nhưng TUYỆT ĐỐI KHÔNG "
                "thay đổi số điện thoại, số tiền, mã chứng từ, biển số xe hoặc tự đoán thông tin mơ hồ. "
                "Nếu có cụm từ mơ hồ, giữ nguyên cụm đó và thêm cảnh báo vào mảng warnings."
            ),
            user_data=rule_text,
            response_schema=_GEMINI_SRI01_SCHEMA,
            fallback_fn=lambda: {"normalized_text": rule_text, "warnings": rule_warnings},
        )

        candidate_text = str(gw_res.output_data.get("normalized_text") or rule_text).strip()
        validated_text, integrity_warnings = self.validate_integrity(raw_text, candidate_text, rule_text)

        merged_warnings: List[str] = list(rule_warnings)
        for w in (gw_res.output_data.get("warnings") or []) + integrity_warnings:
            ws = str(w).strip()
            if ws and ws not in merged_warnings:
                merged_warnings.append(ws)
        if gw_res.prompt_injection_detected:
            merged_warnings.append("Cảnh báo an toàn: phát hiện mẫu văn bản giống chỉ dẫn hệ thống; đã xử lý như dữ liệu thuần túy.")

        changes = self.compute_changes(raw_text, validated_text)

        log_row = AIInteractionLog(
            interaction_code=self.repo.generate_interaction_code(),
            use_case_code="SRI-01",
            entity_type="SERVICE_REQUEST",
            entity_code=req.request_code,
            model_name=gw_res.model_name,
            pipeline_version=PIPELINE_VERSION,
            used_fallback=gw_res.used_fallback,
            status=gw_res.status,
            latency_ms=gw_res.latency_ms,
            input_summary=self.gateway.minimize_pii_for_log(raw_text),
            error_code=gw_res.error_code,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
        )
        self.repo.create_interaction_log(log_row)

        norm_row = RequestNormalizationResult(
            service_request_id=req.id,
            ai_interaction_id=log_row.id,
            original_text=raw_text,
            normalized_text=validated_text,
            changes_json=json.dumps([c.model_dump() for c in changes], ensure_ascii=False),
            warnings_json=json.dumps(merged_warnings, ensure_ascii=False),
            review_status=NormalizationReviewStatus.PENDING_REVIEW.value,
            version=1,
        )
        self.repo.create_normalization_result(norm_row)
        self.db.commit()
        self.db.refresh(norm_row)
        self.db.refresh(log_row)

        logger.info(
            "SRI-01 normalized %s (interaction=%s, model=%s, fallback=%s) by %s",
            req.request_code,
            log_row.interaction_code,
            log_row.model_name,
            log_row.used_fallback,
            actor_username,
        )
        return self._to_item(norm_row, request_code=req.request_code, log_row=log_row)

    def review_normalization(
        self,
        normalization_id: int,
        *,
        decision: str,
        final_text: Optional[str],
        review_note: Optional[str],
        version: int,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> NormalizationResultItem:
        if actor_role != "SAL":
            raise PermissionDeniedError("Chỉ nhân viên Kinh doanh (SAL) mới được rà soát kết quả SRI-01.")

        existing = self.repo.get_normalization_by_id(normalization_id)
        if not existing:
            raise EntityNotFoundError(f"Không tìm thấy bản chuẩn hóa #{normalization_id}.")
        if existing.review_status != NormalizationReviewStatus.PENDING_REVIEW.value:
            raise BusinessRuleViolationError("Bản chuẩn hóa này đã được rà soát trước đó.")

        clean_final: Optional[str] = None
        if decision == NormalizationReviewStatus.ACCEPTED.value:
            clean_final = existing.normalized_text
        elif decision == NormalizationReviewStatus.EDITED.value:
            clean_final = (final_text or "").strip()
            if not clean_final:
                raise BusinessRuleViolationError("Vui lòng nhập nội dung đã chỉnh sửa khi chọn Sửa & Lưu.")
        elif decision == NormalizationReviewStatus.REJECTED.value:
            clean_final = None
        else:
            raise BusinessRuleViolationError("Quyết định rà soát không hợp lệ.")

        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        updated = self.repo.update_normalization_review_with_lock(
            normalization_id=normalization_id,
            expected_version=version,
            review_status=decision,
            final_text=clean_final,
            review_note=(review_note or "").strip() or None,
            reviewed_by_user_id=actor_user_id,
            reviewed_by_username=actor_username,
            reviewed_at=now_utc,
        )
        if updated is None:
            raise ConflictError("Bản chuẩn hóa vừa được cập nhật bởi thao tác khác, vui lòng tải lại.")

        log_row = (
            self.repo.get_interaction_by_id(updated.ai_interaction_id)
            if updated.ai_interaction_id
            else None
        )
        if log_row:
            log_row.feedback_status = decision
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

    def list_ai_logs(
        self,
        *,
        actor_role: Optional[str],
        use_case_code: Optional[str] = None,
        status: Optional[str] = None,
        entity_code: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[AIInteractionLogItem], int]:
        if actor_role not in ("MGR", "ADM"):
            raise PermissionDeniedError("Chỉ Quản lý (MGR) hoặc Quản trị (ADM) mới được xem nhật ký AI.")
        rows, total = self.repo.list_interaction_logs(
            use_case_code=use_case_code,
            status=status,
            entity_code=entity_code,
            page=page,
            page_size=page_size,
        )
        items = [
            AIInteractionLogItem(
                interaction_code=r.interaction_code,
                use_case_code=r.use_case_code,
                entity_type=r.entity_type,
                entity_code=r.entity_code,
                model_name=r.model_name,
                pipeline_version=r.pipeline_version,
                used_fallback=r.used_fallback,
                status=r.status,
                latency_ms=r.latency_ms,
                input_summary=r.input_summary,
                error_code=r.error_code,
                actor_username=r.actor_username,
                feedback_status=r.feedback_status,
                feedback_note=r.feedback_note,
                reviewed_at_display=self._format_hcm(r.reviewed_at),
                created_at_display=self._format_hcm(r.created_at) or "",
            )
            for r in rows
        ]
        return items, total
