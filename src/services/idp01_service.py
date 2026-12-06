import hashlib
import json
import logging
import os
import re
import secrets
from datetime import datetime, timezone
from pathlib import Path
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
from src.models.idp_document import IdpDocumentJob, IdpFieldEditHistory
from src.repositories.ai_repo import AIRepository
from src.schemas.ai_idp01 import (
    IdpExtractedFieldItem,
    IdpFieldEditHistoryItem,
    IdpJobResponse,
    IdpMetricsResponse,
    IdpReviewInput,
)
from src.services.ai_gateway import AIGateway
from src.services.oka01_knowledge_service import ALL_OKA_ROLES

logger = logging.getLogger(__name__)

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
PIPELINE_VERSION = "idp01-v1.0"
MAX_FILE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_RETRIES = 3
CONFIDENCE_THRESHOLD = 0.70

_EXT_TO_MIME = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}

_DOC_TYPE_PATTERNS: List[Tuple[str, List[re.Pattern]]] = [
    ("QUOTE_APPROVAL", [re.compile(r"báo\s*giá|chấp\s*thuận|quotation|quote|QTE-", re.I)]),
    ("POD_DELIVERY", [re.compile(r"biên\s*bản\s*giao\s*nhận|giao\s*hàng|POD|người\s*nhận|ký\s*nhận", re.I)]),
    ("RENTAL_HANDOVER", [re.compile(r"biên\s*bản\s*thuê\s*xe|bàn\s*giao\s*xe|hoàn\s*trả\s*xe|kilomet|km|RNT-", re.I)]),
    ("WAREHOUSE_DOC", [re.compile(r"phiếu\s*kho|nhập\s*kho|xuất\s*kho|tồn\s*kho|LOT-|pallet", re.I)]),
    ("PAYMENT_RECEIPT", [re.compile(r"chứng\s*từ\s*thu|phiếu\s*thu|biên\s*lai|chuyển\s*khoản|tiền\s*mặt|PAY-", re.I)]),
    ("INCIDENT_REPORT", [re.compile(r"phiếu\s*sự\s*cố|biên\s*bản\s*sự\s*cố|hư\s*hỏng|chậm\s*trễ|tai\s*nạn|INC-", re.I)]),
]

_REF_CODE_RE = re.compile(r"\b(?:ORD|TRP|LOT|RNT|QTE|PAY|INC|REQ)-[A-Z0-9-]+\b", re.I)
_DATE_RE = re.compile(r"\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\b")
_AMOUNT_RE = re.compile(r"(?:s[ốo]\s*ti[ềe]n|t[ổo]ng\s*ti[ềe]n|thanh\s*to[áa]n|c[ướu]c|thu)\s*[:=]?\s*([\d.,]+)\s*(?:vnđ|vnd|đ)?\b", re.I)
_QTY_UNIT_RE = re.compile(r"\b(\d+(?:[.,]\d+)?)\s*(pallet|kiện|thùng|bao|tấn|kg|cái)\b", re.I)
_KM_RE = re.compile(r"\b(\d+(?:[.,]\d+)?)\s*(?:km|kilomet)\b", re.I)
_PARTY_FROM_RE = re.compile(r"(?:bên\s*giao|người\s*giao|từ)\s*[:=]?\s*([^,;\n|]{2,60})", re.I)
_PARTY_TO_RE = re.compile(r"(?:bên\s*nhận|người\s*nhận|đến|khách\s*hàng)\s*[:=]?\s*([^,;\n|]{2,60})", re.I)
_BLUR_HANDWRITING_RE = re.compile(r"[ảa]nh\s*m[ờo]|b[ịi]\s*m[ờo]|ch[ữư]\s*vi[ếe]t\s*tay|kh[ôo]ng\s*[đd][ọo]c\s*[đd][ượu]c|blurred|handwritten|unreadable", re.I)

_GEMINI_IDP01_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "doc_type": {"type": "string"},
        "classification_confidence": {"type": "number"},
        "warnings": {"type": "array", "items": {"type": "string"}},
        "fields": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "field_name": {"type": "string"},
                    "field_label": {"type": "string"},
                    "value": {"type": "string"},
                    "source_span": {"type": "string"},
                    "confidence": {"type": "number"},
                },
                "required": ["field_name", "field_label", "confidence"],
            },
        },
    },
    "required": ["doc_type", "classification_confidence", "fields", "warnings"],
}


class IDP01Service:
    """
    IDP-01: Document Classification & Extraction (01_AI_Requirements.pdf).
    - Automation level A1; NEVER creates POSTED warehouse/payment/evidence records
    - Preserves original PDF/JPG/PNG file even if extraction fails
    - Never fabricates unreadable or low-confidence (< 0.70) field values
    - Stores separate edit history with optimistic lock version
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
    def validate_upload(filename: str, file_bytes: bytes) -> Tuple[str, str]:
        if not filename:
            raise BusinessRuleViolationError("Vui lòng chọn tệp chứng từ hợp lệ.")
        ext = Path(filename).suffix.lower()
        if ext not in _EXT_TO_MIME:
            raise BusinessRuleViolationError("Chỉ chấp nhận tệp PDF, JPG hoặc PNG.")
        if not file_bytes or len(file_bytes) == 0:
            raise BusinessRuleViolationError("Tệp chứng từ rỗng.")
        if len(file_bytes) > MAX_FILE_BYTES:
            raise BusinessRuleViolationError("Dung lượng tệp vượt quá giới hạn tối đa 5 MB.")

        # Magic bytes verification
        if ext == ".pdf" and not file_bytes.startswith(b"%PDF-"):
            raise BusinessRuleViolationError("Tệp PDF không hợp lệ (sai chữ ký định dạng).")
        if ext in (".jpg", ".jpeg") and not file_bytes.startswith(b"\xff\xd8\xff"):
            raise BusinessRuleViolationError("Tệp JPG không hợp lệ (sai chữ ký định dạng).")
        if ext == ".png" and not file_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            raise BusinessRuleViolationError("Tệp PNG không hợp lệ (sai chữ ký định dạng).")

        sha256 = hashlib.sha256(file_bytes).hexdigest()
        return _EXT_TO_MIME[ext], sha256

    @staticmethod
    def _extract_printable_text_from_bytes(file_bytes: bytes) -> str:
        """Extract UTF-8/ASCII printable text embedded in PDF or metadata for fallback."""
        try:
            decoded = file_bytes.decode("utf-8", errors="ignore")
        except Exception:
            decoded = ""
        # Strip binary PDF control tokens while preserving Vietnamese/ASCII text
        cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]+", " ", decoded)
        return cleaned[:4000]

    @classmethod
    def deterministic_classify_and_extract(
        cls, text: str, *, filename: str = ""
    ) -> Tuple[str, float, List[IdpExtractedFieldItem], List[str]]:
        src = f"{filename} {text or ''}".strip()
        doc_type = "UNKNOWN"
        cls_conf = 0.45
        for dtype, patterns in _DOC_TYPE_PATTERNS:
            if any(p.search(src) for p in patterns):
                doc_type = dtype
                cls_conf = 0.96
                break

        warnings: List[str] = []
        is_blur_or_hw = bool(_BLUR_HANDWRITING_RE.search(src))
        if is_blur_or_hw:
            warnings.append("Phát hiện cảnh báo ảnh mờ hoặc chữ viết tay; các ô không rõ cần nhân viên rà soát.")

        fields: List[IdpExtractedFieldItem] = []

        m_ref = _REF_CODE_RE.search(src)
        if m_ref:
            fields.append(
                IdpExtractedFieldItem(
                    field_name="reference_code",
                    field_label="Mã hồ sơ",
                    value=m_ref.group(0).upper(),
                    source_span=m_ref.group(0),
                    confidence=0.97,
                )
            )

        m_date = _DATE_RE.search(src)
        if m_date:
            raw_d = m_date.group(1).replace("-", "/")
            fields.append(
                IdpExtractedFieldItem(
                    field_name="document_date",
                    field_label="Ngày chứng từ",
                    value=raw_d,
                    source_span=m_date.group(0),
                    confidence=0.95,
                )
            )

        m_from = _PARTY_FROM_RE.search(src)
        if m_from:
            fields.append(
                IdpExtractedFieldItem(
                    field_name="sender_party",
                    field_label="Bên giao",
                    value=m_from.group(1).strip(),
                    source_span=m_from.group(0).strip(),
                    confidence=0.88,
                )
            )

        m_to = _PARTY_TO_RE.search(src)
        if m_to:
            fields.append(
                IdpExtractedFieldItem(
                    field_name="receiver_party",
                    field_label="Bên nhận",
                    value=m_to.group(1).strip(),
                    source_span=m_to.group(0).strip(),
                    confidence=0.88,
                )
            )

        m_qty = _QTY_UNIT_RE.search(src)
        if m_qty:
            qty_norm = m_qty.group(1).replace(",", ".")
            fields.append(
                IdpExtractedFieldItem(
                    field_name="quantity",
                    field_label="Số lượng",
                    value=qty_norm,
                    source_span=m_qty.group(0),
                    confidence=0.96,
                )
            )
            fields.append(
                IdpExtractedFieldItem(
                    field_name="unit",
                    field_label="Đơn vị",
                    value=m_qty.group(2).upper(),
                    source_span=m_qty.group(0),
                    confidence=0.96,
                )
            )

        m_km = _KM_RE.search(src)
        if m_km:
            fields.append(
                IdpExtractedFieldItem(
                    field_name="kilometers",
                    field_label="Số kilomet",
                    value=m_km.group(1).replace(",", "."),
                    source_span=m_km.group(0),
                    confidence=0.92,
                )
            )

        m_amt = _AMOUNT_RE.search(src)
        if m_amt:
            amt_digits = re.sub(r"[.,]", "", m_amt.group(1))
            if is_blur_or_hw:
                # Never guess unreadable/blurred handwritten amount
                fields.append(
                    IdpExtractedFieldItem(
                        field_name="amount_vnd",
                        field_label="Số tiền (VNĐ)",
                        value=None,
                        source_span=m_amt.group(0),
                        confidence=0.45,
                        needs_manual_review=True,
                        warning="Chữ viết tay/ảnh mờ, không điền đoán giá trị.",
                    )
                )
            else:
                fields.append(
                    IdpExtractedFieldItem(
                        field_name="amount_vnd",
                        field_label="Số tiền (VNĐ)",
                        value=amt_digits,
                        source_span=m_amt.group(0),
                        confidence=0.96,
                    )
                )

        if re.search(r"chuyển\s*khoản|bank", src, re.I):
            fields.append(
                IdpExtractedFieldItem(
                    field_name="payment_method",
                    field_label="Phương thức",
                    value="BANK_TRANSFER",
                    source_span="chuyển khoản",
                    confidence=0.94,
                )
            )
        elif re.search(r"tiền\s*mặt|cash", src, re.I):
            fields.append(
                IdpExtractedFieldItem(
                    field_name="payment_method",
                    field_label="Phương thức",
                    value="CASH",
                    source_span="tiền mặt",
                    confidence=0.94,
                )
            )

        # Enforce < 0.70 guard: never auto-fill low-confidence values
        for f in fields:
            if f.confidence < CONFIDENCE_THRESHOLD:
                f.value = None
                f.needs_manual_review = True
                if not f.warning:
                    f.warning = "Độ tin cậy thấp (< 70%), cần nhân viên nhập/xác nhận."

        return doc_type, cls_conf, fields, warnings

    def _run_extraction_for_job(
        self,
        job: IdpDocumentJob,
        file_bytes: bytes,
        *,
        hint_text: Optional[str] = None,
        actor_user_id: Optional[int],
        actor_username: str,
    ) -> str:
        embedded = self._extract_printable_text_from_bytes(file_bytes)
        combined_hint = f"{hint_text or ''}\n{embedded}".strip()

        def _fallback() -> Dict[str, Any]:
            dt, cc, flds, warns = self.deterministic_classify_and_extract(
                combined_hint, filename=job.original_filename
            )
            return {
                "doc_type": dt,
                "classification_confidence": cc,
                "warnings": warns,
                "fields": [f.model_dump() for f in flds],
            }

        gw_res = self.gateway.run_multimodal_structured(
            use_case_code="IDP-01",
            system_instruction=(
                "Bạn là hệ thống IDP trích xuất chứng từ vận tải. Phân loại vào một trong: "
                "QUOTE_APPROVAL, POD_DELIVERY, RENTAL_HANDOVER, WAREHOUSE_DOC, PAYMENT_RECEIPT, INCIDENT_REPORT. "
                "Trích xuất các trường kèm source_span và confidence (0..1). Nếu mờ hoặc không đọc được, để value rỗng và cảnh báo."
            ),
            user_prompt=f"Tên file: {job.original_filename}. Gợi ý: {hint_text or ''}",
            file_bytes=file_bytes,
            mime_type=job.mime_type,
            response_schema=_GEMINI_IDP01_SCHEMA,
            fallback_fn=_fallback,
        )

        out = gw_res.output_data or _fallback()
        valid_types = {
            "QUOTE_APPROVAL", "POD_DELIVERY", "RENTAL_HANDOVER",
            "WAREHOUSE_DOC", "PAYMENT_RECEIPT", "INCIDENT_REPORT", "UNKNOWN",
        }
        doc_type = str(out.get("doc_type") or "UNKNOWN").upper()
        if doc_type not in valid_types:
            doc_type = "UNKNOWN"
        cls_conf = float(out.get("classification_confidence") or 0.0)
        warnings = [str(w) for w in (out.get("warnings") or [])]

        parsed_fields: List[IdpExtractedFieldItem] = []
        needs_review = bool(warnings) or doc_type == "UNKNOWN" or cls_conf < CONFIDENCE_THRESHOLD
        for raw_f in (out.get("fields") or []):
            conf = float(raw_f.get("confidence") or 0.0)
            val = raw_f.get("value")
            low_conf = conf < CONFIDENCE_THRESHOLD
            if low_conf:
                val = None
                needs_review = True
            parsed_fields.append(
                IdpExtractedFieldItem(
                    field_name=str(raw_f.get("field_name") or ""),
                    field_label=str(raw_f.get("field_label") or raw_f.get("field_name") or ""),
                    value=str(val) if val is not None and str(val).strip() else None,
                    source_span=raw_f.get("source_span"),
                    confidence=conf,
                    needs_manual_review=bool(raw_f.get("needs_manual_review")) or low_conf,
                    warning=raw_f.get("warning"),
                )
            )

        log_obj = AIInteractionLog(
            interaction_code=self.repo.generate_interaction_code(),
            use_case_code="IDP-01",
            entity_type="IDP_DOCUMENT",
            entity_code=job.job_code,
            model_name=gw_res.model_name,
            pipeline_version=PIPELINE_VERSION,
            used_fallback=gw_res.used_fallback,
            status=gw_res.status,
            latency_ms=gw_res.latency_ms,
            input_summary=self.gateway.minimize_pii_for_log(job.original_filename),
            error_code=gw_res.error_code,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
        )
        self.repo.create_interaction_log(log_obj)

        job.ai_interaction_id = log_obj.id
        job.status = "EXTRACTED"
        job.doc_type = doc_type
        job.classification_confidence = cls_conf
        job.extracted_fields_json = json.dumps(
            [f.model_dump() for f in parsed_fields], ensure_ascii=False
        )
        job.warnings_json = json.dumps(warnings, ensure_ascii=False)
        job.needs_manual_review = needs_review
        job.error_message = None
        return "FALLBACK" if gw_res.used_fallback else "GEMINI"

    def upload_and_extract(
        self,
        *,
        filename: str,
        file_bytes: bytes,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: str,
        hint_text: Optional[str] = None,
        simulate_failure: bool = False,
    ) -> IdpJobResponse:
        if actor_role not in ALL_OKA_ROLES:
            raise PermissionDeniedError("Vai trò không có quyền sử dụng IDP-01.")
        if not settings.IDP01_ENABLED:
            raise BusinessRuleViolationError("Tính năng AI IDP-01 hiện đang tạm tắt (IDP01_ENABLED=false).")

        mime_type, sha256 = self.validate_upload(filename, file_bytes)

        upload_dir = Path(settings.IDP_UPLOAD_DIR)
        upload_dir.mkdir(parents=True, exist_ok=True)
        safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(filename).name)
        job_code = f"IDP-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"
        dest_path = upload_dir / f"{job_code}_{safe_name}"
        dest_path.write_bytes(file_bytes)

        job = IdpDocumentJob(
            job_code=job_code,
            original_filename=safe_name[:255],
            storage_path=str(dest_path),
            mime_type=mime_type,
            file_size_bytes=len(file_bytes),
            file_sha256=sha256,
            status="PENDING",
            uploaded_by_user_id=actor_user_id,
            uploaded_by_username=actor_username,
        )
        self.repo.create_idp_job(job)

        provider_src = "FALLBACK"
        try:
            if simulate_failure:
                raise RuntimeError("Simulated OCR pipeline failure")
            provider_src = self._run_extraction_for_job(
                job,
                file_bytes,
                hint_text=hint_text,
                actor_user_id=actor_user_id,
                actor_username=actor_username,
            )
        except Exception as exc:
            logger.error("IDP-01 extraction failed for %s: %s", job_code, exc, exc_info=True)
            job.status = "FAILED"
            job.error_message = "Trích xuất chứng từ gặp sự cố; bản gốc vẫn được bảo toàn để chạy lại."
            job.needs_manual_review = True

        self.db.commit()
        return self._to_response(job, provider_source=provider_src)

    def retry_job(
        self,
        *,
        job_id: int,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: str,
        hint_text: Optional[str] = None,
    ) -> IdpJobResponse:
        if actor_role not in ALL_OKA_ROLES:
            raise PermissionDeniedError("Vai trò không có quyền chạy lại job IDP-01.")
        if not settings.IDP01_ENABLED:
            raise BusinessRuleViolationError("Tính năng AI IDP-01 hiện đang tạm tắt (IDP01_ENABLED=false).")

        job = self.repo.get_idp_job_by_id(job_id)
        if not job:
            raise EntityNotFoundError(f"Không tìm thấy job chứng từ #{job_id}.")
        if job.retry_count >= MAX_RETRIES:
            raise BusinessRuleViolationError(f"Đã vượt quá số lần chạy lại tối đa ({MAX_RETRIES} lần).")
        if not os.path.isfile(job.storage_path):
            raise BusinessRuleViolationError("Không tìm thấy tệp gốc để chạy lại.")

        job.retry_count += 1
        file_bytes = Path(job.storage_path).read_bytes()
        provider_src = self._run_extraction_for_job(
            job,
            file_bytes,
            hint_text=hint_text,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
        )
        self.db.commit()
        return self._to_response(job, provider_source=provider_src)

    def review_job(
        self,
        *,
        job_id: int,
        payload: IdpReviewInput,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: str,
    ) -> IdpJobResponse:
        if actor_role not in ALL_OKA_ROLES:
            raise PermissionDeniedError("Vai trò không có quyền rà soát chứng từ IDP-01.")

        job = self.repo.get_idp_job_by_id(job_id)
        if not job:
            raise EntityNotFoundError(f"Không tìm thấy job chứng từ #{job_id}.")

        orig_fields = [IdpExtractedFieldItem(**f) for f in json.loads(job.extracted_fields_json or "[]")]
        orig_map = {f.field_name: f for f in orig_fields}
        updates_map = {u.field_name: u.value for u in payload.field_updates}

        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        histories: List[IdpFieldEditHistory] = []
        reviewed_fields: List[IdpExtractedFieldItem] = []

        any_changed = False
        for f in orig_fields:
            new_val = updates_map.get(f.field_name, f.value)
            old_str = f.value or ""
            new_str = (new_val or "").strip() if new_val is not None else ""
            if f.field_name in updates_map and new_str != old_str.strip():
                any_changed = True
                histories.append(
                    IdpFieldEditHistory(
                        job_id=job.id,
                        field_name=f.field_name,
                        old_value=f.value,
                        new_value=new_str or None,
                        edited_by_user_id=actor_user_id,
                        edited_by_username=actor_username,
                        edited_at=now_utc,
                    )
                )
            reviewed_fields.append(
                IdpExtractedFieldItem(
                    field_name=f.field_name,
                    field_label=f.field_label,
                    value=new_str or None,
                    source_span=f.source_span,
                    confidence=f.confidence,
                    needs_manual_review=False,
                    warning=f.warning,
                )
            )

        # Also record any newly added field edits
        for fname, new_val in updates_map.items():
            if fname not in orig_map and new_val is not None and new_val.strip():
                any_changed = True
                histories.append(
                    IdpFieldEditHistory(
                        job_id=job.id,
                        field_name=fname,
                        old_value=None,
                        new_value=new_val.strip(),
                        edited_by_user_id=actor_user_id,
                        edited_by_username=actor_username,
                        edited_at=now_utc,
                    )
                )

        final_status = payload.decision
        if final_status == "CONFIRMED" and any_changed:
            final_status = "CORRECTED"

        updated = self.repo.update_idp_review_with_lock(
            job_id=job_id,
            expected_version=payload.version,
            status=final_status,
            reviewed_fields_json=json.dumps(
                [rf.model_dump() for rf in reviewed_fields], ensure_ascii=False
            ),
            reviewed_by_user_id=actor_user_id,
            reviewed_by_username=actor_username,
            reviewed_at=now_utc,
        )
        if updated is None:
            raise ConflictError("Chứng từ IDP-01 đã được cập nhật bởi phiên khác. Vui lòng tải lại.")

        if histories:
            self.repo.create_idp_edit_histories(histories)

        if updated.ai_interaction_id:
            fb_map = {"CONFIRMED": "ACCEPTED", "CORRECTED": "EDITED", "REJECTED": "REJECTED"}
            log = self.repo.get_interaction_by_id(updated.ai_interaction_id)
            if log:
                log.feedback_status = fb_map.get(final_status, "ACCEPTED")
                log.feedback_note = payload.review_note
                log.reviewed_at = now_utc

        self.db.commit()
        return self._to_response(updated)

    def get_job_detail(self, job_id: int) -> IdpJobResponse:
        job = self.repo.get_idp_job_by_id(job_id)
        if not job:
            raise EntityNotFoundError(f"Không tìm thấy job chứng từ #{job_id}.")
        return self._to_response(job)

    def get_job_file_info(self, job_id: int, actor_role: str) -> Tuple[str, str, str]:
        if actor_role not in ALL_OKA_ROLES:
            raise PermissionDeniedError("Không có quyền xem tệp chứng từ.")
        job = self.repo.get_idp_job_by_id(job_id)
        if not job or not os.path.isfile(job.storage_path):
            raise EntityNotFoundError(f"Không tìm thấy tệp gốc của job #{job_id}.")
        return job.storage_path, job.mime_type, job.original_filename

    def list_recent_jobs(self) -> List[IdpJobResponse]:
        return [self._to_response(j) for j in self.repo.list_recent_idp_jobs(limit=15)]

    def get_metrics(self, *, actor_role: str) -> IdpMetricsResponse:
        if actor_role not in ("MGR", "ADM"):
            raise PermissionDeniedError("Chỉ MGR hoặc ADM mới có quyền xem thống kê chất lượng IDP-01.")
        return IdpMetricsResponse(**self.repo.get_idp01_metrics())

    def _to_response(
        self, job: IdpDocumentJob, provider_source: str = "FALLBACK"
    ) -> IdpJobResponse:
        ext_fields = [
            IdpExtractedFieldItem(**f)
            for f in json.loads(job.extracted_fields_json or "[]")
        ]
        rev_fields = (
            [IdpExtractedFieldItem(**f) for f in json.loads(job.reviewed_fields_json)]
            if job.reviewed_fields_json is not None
            else None
        )
        hist_rows = self.repo.list_idp_edit_histories(job.id)
        hist_items = [
            IdpFieldEditHistoryItem(
                field_name=h.field_name,
                old_value=h.old_value,
                new_value=h.new_value,
                edited_by_username=h.edited_by_username,
                edited_at_display=self._format_hcm(h.edited_at),
            )
            for h in hist_rows
        ]
        return IdpJobResponse(
            job_id=job.id,
            job_code=job.job_code,
            original_filename=job.original_filename,
            mime_type=job.mime_type,
            file_size_bytes=job.file_size_bytes,
            status=job.status,
            retry_count=job.retry_count,
            doc_type=job.doc_type,
            classification_confidence=job.classification_confidence,
            extracted_fields=ext_fields,
            reviewed_fields=rev_fields,
            warnings=json.loads(job.warnings_json or "[]"),
            needs_manual_review=job.needs_manual_review,
            error_message=job.error_message,
            edit_history=hist_items,
            uploaded_by_username=job.uploaded_by_username,
            reviewed_by_username=job.reviewed_by_username,
            reviewed_at_display=self._format_hcm(job.reviewed_at),
            version=job.version,
            provider_source=provider_source,
            created_at_display=self._format_hcm(job.created_at),
        )
