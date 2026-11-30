from datetime import datetime
import re
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from src.models.warehouse_adjustment import AdjustmentStatus, AdjustmentType
from src.services.service_request_service import ServiceRequestService

_DANGEROUS_HTML_RE = re.compile(
    r"<\s*script|</\s*script|javascript:|on\w+\s*=|<[^>]+>",
    re.IGNORECASE,
)


def _contains_dangerous_html(value: str) -> bool:
    return bool(_DANGEROUS_HTML_RE.search(value))


def _sanitize_plain_text(value: str, *, max_length: int) -> Optional[str]:
    cleaned = ServiceRequestService.sanitize_plain_text(value)
    if cleaned is None:
        return None
    cleaned = cleaned.strip()
    if len(cleaned) > max_length:
        raise ValueError(f"Độ dài tối đa {max_length} ký tự.")
    return cleaned

_VALID_TYPES = {t.value for t in AdjustmentType}
_VALID_STATUSES = {s.value for s in AdjustmentStatus}


def _clean_text(
    value: Optional[str],
    *,
    field_label: str,
    max_len: int,
    min_len: int = 0,
    required: bool = False,
    upper: bool = False,
) -> Optional[str]:
    if value is None:
        if required:
            raise ValueError(f"{field_label} là bắt buộc.")
        return None
    if _contains_dangerous_html(value):
        raise ValueError(
            f"{field_label} chứa ký tự hoặc thẻ HTML không hợp lệ (NFR-12)."
        )
    cleaned = _sanitize_plain_text(value, max_length=max_len) or ""
    if upper:
        cleaned = cleaned.upper()
    if len(cleaned) == 0:
        if required:
            raise ValueError(f"{field_label} là bắt buộc.")
        return None
    if min_len > 0 and len(cleaned) < min_len:
        raise ValueError(f"{field_label} phải có ít nhất {min_len} ký tự.")
    return cleaned


class AdjustmentCreateRequest(BaseModel):
    """Input schema when WHS proposes a WHS-05 adjustment (PENDING)."""

    adjustment_type: Literal["INBOUND_DECREASE", "OUTBOUND_RETURN"]
    source_receipt_code: str = Field(..., min_length=3, max_length=30)
    source_line_id: int = Field(..., ge=1)
    adjustment_quantity: int = Field(..., gt=0)
    requested_at: datetime
    reason: str = Field(..., min_length=3, max_length=1000)
    idempotency_key: Optional[str] = Field(default=None, max_length=80)

    @field_validator("source_receipt_code")
    @classmethod
    def validate_source_code(cls, v: str) -> str:
        res = _clean_text(
            v, field_label="Mã chứng từ nguồn", max_len=30, min_len=3, required=True, upper=True
        )
        assert res is not None
        return res

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, v: str) -> str:
        res = _clean_text(
            v, field_label="Lý do điều chỉnh", max_len=1000, min_len=3, required=True
        )
        assert res is not None
        return res

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency(cls, v: Optional[str]) -> Optional[str]:
        return _clean_text(v, field_label="Khóa chống lặp", max_len=80)


class AdjustmentApproveRequest(BaseModel):
    """Input schema when MGR approves a PENDING adjustment."""

    version: int = Field(..., ge=1)
    decision_note: Optional[str] = Field(default=None, max_length=1000)
    idempotency_key: Optional[str] = Field(default=None, max_length=80)

    @field_validator("decision_note")
    @classmethod
    def validate_note(cls, v: Optional[str]) -> Optional[str]:
        return _clean_text(v, field_label="Ghi chú phê duyệt", max_len=1000)

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency(cls, v: Optional[str]) -> Optional[str]:
        return _clean_text(v, field_label="Khóa chống lặp", max_len=80)


class AdjustmentRejectRequest(BaseModel):
    """Input schema when MGR rejects a PENDING adjustment (mandatory reason)."""

    version: int = Field(..., ge=1)
    decision_note: str = Field(..., min_length=3, max_length=1000)
    idempotency_key: Optional[str] = Field(default=None, max_length=80)

    @field_validator("decision_note")
    @classmethod
    def validate_note(cls, v: str) -> str:
        res = _clean_text(
            v, field_label="Lý do từ chối", max_len=1000, min_len=3, required=True
        )
        assert res is not None
        return res

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency(cls, v: Optional[str]) -> Optional[str]:
        return _clean_text(v, field_label="Khóa chống lặp", max_len=80)


class AdjustmentQueueFilter(BaseModel):
    """Sanitized filter criteria for GET /api/v1/warehouse/adjustments & SSR queue."""

    lot_code: Optional[str] = Field(default=None, max_length=30)
    status: Optional[str] = Field(default=None, max_length=20)
    adjustment_type: Optional[str] = Field(default=None, max_length=30)
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=15, ge=1, le=50)

    @field_validator("lot_code")
    @classmethod
    def validate_lot_code(cls, v: Optional[str]) -> Optional[str]:
        return _clean_text(v, field_label="Mã lô", max_len=30, upper=True)

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: Optional[str]) -> Optional[str]:
        cleaned = _clean_text(v, field_label="Trạng thái", max_len=20, upper=True)
        if cleaned is not None and cleaned not in _VALID_STATUSES:
            raise ValueError(
                "Trạng thái điều chỉnh không hợp lệ; chỉ chấp nhận PENDING, POSTED, REJECTED."
            )
        return cleaned

    @field_validator("adjustment_type")
    @classmethod
    def validate_type(cls, v: Optional[str]) -> Optional[str]:
        cleaned = _clean_text(v, field_label="Loại điều chỉnh", max_len=30, upper=True)
        if cleaned is not None and cleaned not in _VALID_TYPES:
            raise ValueError(
                "Loại điều chỉnh không hợp lệ; chỉ chấp nhận INBOUND_DECREASE, OUTBOUND_RETURN."
            )
        return cleaned


class AdjustableSourceLineOption(BaseModel):
    """Selectable POSTED GRN/GIN source line with remaining BR-12 capacity."""

    adjustment_type: Literal["INBOUND_DECREASE", "OUTBOUND_RETURN"]
    receipt_code: str
    receipt_status: str
    occurred_at_display: str
    source_line_id: int
    warehouse_lot_line_id: int
    item_code: str
    item_description: str
    counting_unit: str
    original_quantity: int
    already_adjusted_quantity: int
    pending_requested_quantity: int
    remaining_adjustable_quantity: int
    current_lot_stock_quantity: int
    max_allowed_quantity: int


class AdjustmentSummaryItem(BaseModel):
    """Summary item for adjustment queue, lot dossier & API listing."""

    id: int
    adjustment_code: str
    lot_code: str
    order_code: Optional[str] = None
    order_status: Optional[str] = None
    adjustment_type: str
    adjustment_type_label: str
    source_receipt_code: str
    source_receipt_url: str
    source_line_id: int
    warehouse_lot_line_id: int
    item_code: str
    item_description: str
    counting_unit: str
    adjustment_quantity: int
    stock_delta_display: str
    status: str
    reason: str
    has_evidence: bool = False
    evidence_filename: Optional[str] = None
    requested_at_display: str
    requested_by_username: str
    decided_by_username: Optional[str] = None
    decided_at_display: Optional[str] = None
    decision_note: Optional[str] = None
    version: int = 1
    can_approve: bool = False
    can_reject: bool = False


class AdjustmentDetail(AdjustmentSummaryItem):
    """Full reconciliation detail view for one WHS-05 adjustment document."""

    requested_at_iso: str
    evidence_mime_type: Optional[str] = None
    evidence_size_bytes: Optional[int] = None
    source_original_quantity: int
    source_already_adjusted_quantity: int
    source_remaining_adjustable_quantity: int
    current_lot_stock_quantity: int
    can_upload_evidence: bool = False
    idempotent_replay: bool = False
