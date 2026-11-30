from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator

from src.services.service_request_service import ServiceRequestService


def _clean_inbound_text(
    val: Optional[str], *, field_label: str, min_len: int = 0, max_len: int = 1000
) -> str:
    cleaned = ServiceRequestService.sanitize_plain_text(val) or ""
    if min_len and len(cleaned) < min_len:
        raise ValueError(f"{field_label} tối thiểu {min_len} ký tự.")
    if len(cleaned) > max_len:
        raise ValueError(f"{field_label} tối đa {max_len} ký tự.")
    return cleaned


class InboundReceiptLineInput(BaseModel):
    """Input line for creating or updating a WHS-02 DRAFT inbound receipt."""

    warehouse_lot_line_id: int = Field(..., gt=0)
    received_quantity: int = Field(..., gt=0)
    line_condition: Optional[str] = Field(default=None, max_length=255)
    line_notes: Optional[str] = Field(default=None, max_length=500)

    @field_validator("line_condition")
    @classmethod
    def validate_line_condition(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = _clean_inbound_text(v, field_label="Tình trạng dòng hàng", max_len=255)
        return cleaned or None

    @field_validator("line_notes")
    @classmethod
    def validate_line_notes(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = _clean_inbound_text(v, field_label="Ghi chú dòng hàng", max_len=500)
        return cleaned or None


class InboundReceiptDraftRequest(BaseModel):
    """Create or update a WHS-02 DRAFT inbound receipt per TPL-WHS-001."""

    received_at: datetime
    handover_person: str = Field(..., min_length=2, max_length=150)
    cargo_condition: str = Field(..., min_length=2, max_length=255)
    has_discrepancy: bool = Field(default=False)
    discrepancy_reason: Optional[str] = Field(default=None, max_length=1000)
    notes: Optional[str] = Field(default=None, max_length=2000)
    version: Optional[int] = Field(default=None, ge=1)
    lines: List[InboundReceiptLineInput] = Field(..., min_length=1)

    @field_validator("handover_person")
    @classmethod
    def validate_handover_person(cls, v: str) -> str:
        return _clean_inbound_text(v, field_label="Người giao hàng", min_len=2, max_len=150)

    @field_validator("cargo_condition")
    @classmethod
    def validate_cargo_condition(cls, v: str) -> str:
        return _clean_inbound_text(v, field_label="Tình trạng hàng", min_len=2, max_len=255)

    @field_validator("discrepancy_reason")
    @classmethod
    def validate_discrepancy_reason(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = _clean_inbound_text(v, field_label="Lý do chênh lệch", max_len=1000)
        return cleaned or None

    @field_validator("notes")
    @classmethod
    def validate_notes(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = _clean_inbound_text(v, field_label="Ghi chú phiếu nhập", max_len=2000)
        return cleaned or None


class InboundReceiptConfirmRequest(BaseModel):
    """Confirm a DRAFT inbound receipt to POSTED (NFR-05 atomic & idempotent)."""

    version: int = Field(..., ge=1)
    idempotency_key: Optional[str] = Field(default=None, max_length=80)


class InboundReceiptCancelRequest(BaseModel):
    """Cancel a DRAFT inbound receipt to CANCELLED."""

    version: int = Field(..., ge=1)
    cancel_reason: Optional[str] = Field(default=None, max_length=500)

    @field_validator("cancel_reason")
    @classmethod
    def validate_cancel_reason(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = _clean_inbound_text(v, field_label="Lý do hủy phiếu", max_len=500)
        return cleaned or None


class InboundReceiptLineOutput(BaseModel):
    id: int
    warehouse_lot_line_id: int
    item_code: str
    item_description: str
    counting_unit: str
    planned_quantity: int
    received_quantity: int
    line_condition: Optional[str] = None
    line_notes: Optional[str] = None


class InboundReceiptSummaryItem(BaseModel):
    id: int
    receipt_code: str
    lot_code: str
    order_code: Optional[str] = None
    status: str
    received_at_display: str
    handover_person: str
    cargo_condition: str
    has_discrepancy: bool = False
    discrepancy_reason: Optional[str] = None
    has_evidence: bool = False
    evidence_filename: Optional[str] = None
    total_lines: int = 0
    created_by_username: str
    confirmed_by_username: Optional[str] = None
    confirmed_at_display: Optional[str] = None
    version: int = 1
    can_edit: bool = False
    can_confirm: bool = False
    can_cancel: bool = False


class InboundReceiptDetail(InboundReceiptSummaryItem):
    received_at_iso: str
    notes: Optional[str] = None
    cancel_reason: Optional[str] = None
    cancelled_by_username: Optional[str] = None
    cancelled_at_display: Optional[str] = None
    evidence_mime_type: Optional[str] = None
    evidence_size_bytes: Optional[int] = None
    lines: List[InboundReceiptLineOutput] = Field(default_factory=list)
    idempotent_replay: bool = False
