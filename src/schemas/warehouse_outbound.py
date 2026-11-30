from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator

from src.services.service_request_service import ServiceRequestService


def _clean_outbound_text(
    val: Optional[str], *, field_label: str, min_len: int = 0, max_len: int = 1000
) -> str:
    cleaned = ServiceRequestService.sanitize_plain_text(val) or ""
    if min_len and len(cleaned) < min_len:
        raise ValueError(f"{field_label} tối thiểu {min_len} ký tự.")
    if len(cleaned) > max_len:
        raise ValueError(f"{field_label} tối đa {max_len} ký tự.")
    return cleaned


class OutboundReceiptLineInput(BaseModel):
    """Input line for creating or updating a WHS-03 DRAFT outbound receipt."""

    warehouse_lot_line_id: int = Field(..., gt=0)
    issued_quantity: int = Field(..., gt=0)
    line_notes: Optional[str] = Field(default=None, max_length=500)

    @field_validator("line_notes")
    @classmethod
    def validate_line_notes(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = _clean_outbound_text(v, field_label="Ghi chú dòng xuất", max_len=500)
        return cleaned or None


class OutboundReceiptDraftRequest(BaseModel):
    """Create or update a WHS-03 DRAFT outbound receipt per TPL-WHS-001."""

    issued_at: datetime
    recipient_name: str = Field(..., min_length=2, max_length=150)
    destination_unit: str = Field(..., min_length=2, max_length=255)
    linked_transport_order_code: Optional[str] = Field(default=None, max_length=30)
    notes: Optional[str] = Field(default=None, max_length=2000)
    version: Optional[int] = Field(default=None, ge=1)
    lines: List[OutboundReceiptLineInput] = Field(..., min_length=1)

    @field_validator("recipient_name")
    @classmethod
    def validate_recipient_name(cls, v: str) -> str:
        return _clean_outbound_text(v, field_label="Người nhận hàng", min_len=2, max_len=150)

    @field_validator("destination_unit")
    @classmethod
    def validate_destination_unit(cls, v: str) -> str:
        return _clean_outbound_text(
            v, field_label="Điểm / đơn vị nhận", min_len=2, max_len=255
        )

    @field_validator("linked_transport_order_code")
    @classmethod
    def validate_linked_transport_code(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = _clean_outbound_text(
            v, field_label="Đơn vận tải liên kết", max_len=30
        ).upper()
        return cleaned or None

    @field_validator("notes")
    @classmethod
    def validate_notes(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = _clean_outbound_text(v, field_label="Ghi chú phiếu xuất", max_len=2000)
        return cleaned or None


class OutboundReceiptConfirmRequest(BaseModel):
    """Confirm a DRAFT outbound receipt to POSTED (NFR-05 atomic & idempotent)."""

    version: int = Field(..., ge=1)
    idempotency_key: Optional[str] = Field(default=None, max_length=80)


class OutboundReceiptCancelRequest(BaseModel):
    """Cancel a DRAFT outbound receipt to CANCELLED."""

    version: int = Field(..., ge=1)
    cancel_reason: Optional[str] = Field(default=None, max_length=500)

    @field_validator("cancel_reason")
    @classmethod
    def validate_cancel_reason(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = _clean_outbound_text(v, field_label="Lý do hủy phiếu", max_len=500)
        return cleaned or None


class OutboundTransportSummary(BaseModel):
    """Minimal coordination summary of linked transport order (WHS-03 / WHS-04 ACL-safe)."""

    order_code: str
    trip_reference_code: Optional[str] = None
    order_status: str
    trip_status: Optional[str] = None
    pickup_address: Optional[str] = None
    delivery_address: Optional[str] = None


class OutboundReceiptLineOutput(BaseModel):
    id: int
    warehouse_lot_line_id: int
    item_code: str
    item_description: str
    counting_unit: str
    issued_quantity: int
    live_stock_quantity: int = 0
    line_notes: Optional[str] = None


class OutboundReceiptSummaryItem(BaseModel):
    id: int
    receipt_code: str
    lot_code: str
    order_code: Optional[str] = None
    status: str
    issued_at_display: str
    recipient_name: str
    destination_unit: str
    linked_transport_order_code: Optional[str] = None
    total_lines: int = 0
    created_by_username: str
    confirmed_by_username: Optional[str] = None
    confirmed_at_display: Optional[str] = None
    version: int = 1
    can_edit: bool = False
    can_confirm: bool = False
    can_cancel: bool = False


class OutboundReceiptDetail(OutboundReceiptSummaryItem):
    issued_at_iso: str
    notes: Optional[str] = None
    cancel_reason: Optional[str] = None
    cancelled_by_username: Optional[str] = None
    cancelled_at_display: Optional[str] = None
    linked_transport: Optional[OutboundTransportSummary] = None
    lines: List[OutboundReceiptLineOutput] = Field(default_factory=list)
    non_reserving_notice: str = (
        "Phiếu xuất nháp DRAFT chưa trừ tồn và không giữ trước số lượng; "
        "tồn kho thực tế sẽ được kiểm tra lại tại thời điểm xác nhận POSTED."
    )
    idempotent_replay: bool = False
