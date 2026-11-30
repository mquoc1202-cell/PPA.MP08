import re
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.schemas.warehouse_adjustment import AdjustmentSummaryItem
from src.schemas.warehouse_inbound import InboundReceiptSummaryItem
from src.schemas.warehouse_outbound import OutboundReceiptSummaryItem

_DANGEROUS_HTML_RE = re.compile(r"<\s*script|</\s*script|javascript:|on\w+\s*=", re.IGNORECASE)
_ITEM_CODE_RE = re.compile(r"^[A-Za-z0-9._-]+$")


def _clean_safe_text(value: str, *, field_label: str, min_len: int, max_len: int) -> str:
    cleaned = (value or "").strip()
    if len(cleaned) < min_len or len(cleaned) > max_len:
        raise ValueError(f"{field_label} bắt buộc từ {min_len} đến {max_len} ký tự.")
    if _DANGEROUS_HTML_RE.search(cleaned):
        raise ValueError(f"{field_label} chứa nội dung không an toàn (NFR-12).")
    return cleaned


def _clean_item_code(value: str) -> str:
    cleaned = (value or "").strip().upper()
    if len(cleaned) < 2 or len(cleaned) > 60:
        raise ValueError("Mã hàng bắt buộc từ 2 đến 60 ký tự.")
    if _DANGEROUS_HTML_RE.search(cleaned) or not _ITEM_CODE_RE.match(cleaned):
        raise ValueError("Mã hàng chỉ được chứa chữ, số, dấu gạch ngang (-), gạch dưới (_) hoặc dấu chấm.")
    return cleaned


class WarehouseLotLineInput(BaseModel):
    """
    Input schema for adding or preparing a WarehouseLotLine (WHS-01).
    Cites specs/027-warehouse-lot-creation/data-model.md WarehouseLotLineInput.
    """

    model_config = ConfigDict(extra="forbid")

    item_code: str
    item_description: str
    counting_unit: str
    planned_quantity: int = Field(..., ge=1)

    @field_validator("item_code")
    @classmethod
    def validate_item_code(cls, v: str) -> str:
        return _clean_item_code(v)

    @field_validator("item_description")
    @classmethod
    def validate_item_description(cls, v: str) -> str:
        return _clean_safe_text(v, field_label="Tên hàng hóa", min_len=2, max_len=300)

    @field_validator("counting_unit")
    @classmethod
    def validate_counting_unit(cls, v: str) -> str:
        return _clean_safe_text(v, field_label="Đơn vị đếm", min_len=1, max_len=30)


class WarehouseLotAddLineRequest(WarehouseLotLineInput):
    """Input DTO for appending a new line to an existing non-terminal WarehouseLot (WHS-01)."""

    version: Optional[int] = Field(default=None, ge=1)


class WarehouseLotCreateRequest(BaseModel):
    """
    Create or finalize preparation of a 1-1 WarehouseLot from a CONFIRMED WAREHOUSE order (WHS-01).
    Cites specs/027-warehouse-lot-creation/data-model.md WarehouseLotCreateRequest.
    """

    model_config = ConfigDict(extra="forbid")

    order_code: str
    customer_id: Optional[int] = Field(default=None, ge=1)
    expected_inbound_time: Optional[datetime] = None
    expected_outbound_time: Optional[datetime] = None
    storage_requirements: Optional[str] = Field(default=None, max_length=2000)
    handling_notes: Optional[str] = Field(default=None, max_length=2000)
    lines: List[WarehouseLotLineInput] = Field(..., min_length=1)
    idempotency_key: Optional[str] = Field(default=None, max_length=80)

    @field_validator("order_code")
    @classmethod
    def validate_order_code(cls, v: str) -> str:
        cleaned = (v or "").strip().upper()
        if len(cleaned) < 5 or len(cleaned) > 30:
            raise ValueError("Mã đơn kho bắt buộc từ 5 đến 30 ký tự.")
        return cleaned

    @field_validator("storage_requirements")
    @classmethod
    def validate_storage_requirements(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        return _clean_safe_text(cleaned, field_label="Yêu cầu bảo quản", min_len=1, max_len=2000)

    @field_validator("handling_notes")
    @classmethod
    def validate_handling_notes(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        return _clean_safe_text(cleaned, field_label="Ghi chú tiếp nhận kho", min_len=1, max_len=2000)

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency_key(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None

    @model_validator(mode="after")
    def validate_unique_line_codes(self):
        seen = set()
        for line in self.lines:
            if line.item_code in seen:
                raise ValueError(f"Mã hàng '{line.item_code}' bị trùng lặp trong cùng lô hàng (BR-10).")
            seen.add(line.item_code)
        return self


class WarehouseLotUpdateRequest(BaseModel):
    """
    Update lot schedule, contact, or pre-inbound storage notes (WHS only, customer locked).
    Cites specs/027-warehouse-lot-creation/data-model.md WarehouseLotUpdateRequest.
    """

    model_config = ConfigDict(extra="forbid")

    customer_id: Optional[int] = Field(default=None, ge=1)
    expected_inbound_time: Optional[datetime] = None
    expected_outbound_time: Optional[datetime] = None
    contact_name: Optional[str] = Field(default=None, max_length=200)
    contact_phone: Optional[str] = Field(default=None, max_length=20)
    storage_requirements: Optional[str] = Field(default=None, max_length=2000)
    handling_notes: Optional[str] = Field(default=None, max_length=2000)
    version: int = Field(..., ge=1)

    @field_validator("contact_name")
    @classmethod
    def validate_contact_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        return _clean_safe_text(cleaned, field_label="Người liên hệ kho", min_len=2, max_len=200)

    @field_validator("contact_phone")
    @classmethod
    def validate_contact_phone(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        return _clean_safe_text(cleaned, field_label="SĐT liên hệ", min_len=8, max_len=20)

    @field_validator("storage_requirements")
    @classmethod
    def validate_storage_req(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return ""
        return _clean_safe_text(cleaned, field_label="Yêu cầu bảo quản", min_len=1, max_len=2000)

    @field_validator("handling_notes")
    @classmethod
    def validate_notes(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return ""
        return _clean_safe_text(cleaned, field_label="Ghi chú tiếp nhận kho", min_len=1, max_len=2000)


class WarehouseLotLineUpdateRequest(BaseModel):
    """
    Update a lot line. Once has_transactions=True, changing item_code or counting_unit is forbidden.
    Cites specs/027-warehouse-lot-creation/data-model.md WarehouseLotLineUpdateRequest.
    """

    model_config = ConfigDict(extra="forbid")

    item_code: Optional[str] = Field(default=None, max_length=60)
    item_description: Optional[str] = Field(default=None, max_length=300)
    counting_unit: Optional[str] = Field(default=None, max_length=30)
    planned_quantity: Optional[int] = Field(default=None, ge=1)
    version: int = Field(..., ge=1)

    @field_validator("item_code")
    @classmethod
    def validate_item_code(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return _clean_item_code(v)

    @field_validator("item_description")
    @classmethod
    def validate_item_description(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return _clean_safe_text(v, field_label="Tên hàng hóa", min_len=2, max_len=300)

    @field_validator("counting_unit")
    @classmethod
    def validate_counting_unit(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return _clean_safe_text(v, field_label="Đơn vị đếm", min_len=1, max_len=30)


class WarehousePendingOrderItem(BaseModel):
    order_code: str
    status: str
    customer_id: int
    customer_name: str
    customer_code: str
    linked_lot_code: Optional[str] = None
    lot_prepared: bool = False
    expected_schedule_display: str


class WarehouseLotLineItem(BaseModel):
    id: int
    item_code: str
    item_description: str
    counting_unit: str
    planned_quantity: int
    current_stock_quantity: int
    total_received_quantity: int = 0
    total_issued_quantity: int = 0
    variance_quantity: int = 0
    has_transactions: bool = False
    can_edit_identity: bool = False


class WarehouseUnitTotalItem(BaseModel):
    counting_unit: str
    line_count: int
    total_planned_quantity: int
    total_current_stock: int
    total_received_quantity: int = 0
    total_issued_quantity: int = 0


class WarehouseLotAuditItem(BaseModel):
    id: int
    action: str
    previous_status: Optional[str] = None
    new_status: str
    actor_username: str
    actor_role: str
    change_summary: str
    created_at_display: str


class WarehouseLotSummaryItem(BaseModel):
    id: int
    lot_code: str
    order_code: Optional[str] = None
    order_status: Optional[str] = None
    status: str
    customer_id: int
    customer_name: str
    customer_code: Optional[str] = None
    cargo_description: str
    expected_inbound_display: str
    expected_outbound_display: str
    line_count: int = 0
    is_prepared: bool = False
    version: int = 1


class WarehouseLotDetail(WarehouseLotSummaryItem):
    contact_name: str
    contact_phone: str
    expected_inbound_iso: str
    expected_outbound_iso: str
    storage_requirements: Optional[str] = None
    handling_notes: Optional[str] = None
    prepared_by_username: Optional[str] = None
    prepared_at_display: Optional[str] = None
    first_inbound_display: Optional[str] = None
    open_draft_receipt_count: int = 0
    open_draft_outbound_count: int = 0
    pending_adjustment_count: int = 0
    can_edit_lot: bool = False
    can_add_line: bool = False
    can_create_receipt: bool = False
    can_create_outbound: bool = False
    can_create_adjustment: bool = False
    edit_block_reason: Optional[str] = None
    lines: List[WarehouseLotLineItem] = Field(default_factory=list)
    unit_totals: List[WarehouseUnitTotalItem] = Field(default_factory=list)
    inbound_receipts: List[InboundReceiptSummaryItem] = Field(default_factory=list)
    outbound_receipts: List[OutboundReceiptSummaryItem] = Field(default_factory=list)
    adjustment_receipts: List[AdjustmentSummaryItem] = Field(default_factory=list)
    audit_logs: List[WarehouseLotAuditItem] = Field(default_factory=list)
    # WHS-06 completion display fields
    can_close_lot: bool = False
    completed_at_display: Optional[str] = None
    completed_by_username: Optional[str] = None
    completion_note: Optional[str] = None
    pending_surcharge_count: int = 0
    idempotent_replay: bool = False


# ---------------------------------------------------------------------------
# WHS-06: Completion readiness & request schemas
# ---------------------------------------------------------------------------

class WarehouseLotLineStockItem(BaseModel):
    """DTO for a lot line that still has stock > 0 — used in readiness blockers."""
    line_id: int
    item_code: str
    item_description: str
    counting_unit: str
    current_stock_quantity: int


class WarehouseLotCompletionReadiness(BaseModel):
    """
    Readiness checklist response for GET /lots/{lot_code}/completion-readiness (WHS-06).
    can_complete=True means all guards pass and WHS may proceed to close the lot.
    """
    lot_code: str
    lot_status: str
    order_code: Optional[str] = None
    order_status: Optional[str] = None
    can_complete: bool
    blocker_summary: Optional[str] = None
    lines_with_stock: List[WarehouseLotLineStockItem] = Field(default_factory=list)
    open_draft_inbound_codes: List[str] = Field(default_factory=list)
    open_draft_outbound_codes: List[str] = Field(default_factory=list)
    pending_adjustment_codes: List[str] = Field(default_factory=list)
    pending_surcharge_codes: List[str] = Field(default_factory=list)


class WarehouseLotCompleteRequest(BaseModel):
    """
    Request body for POST /lots/{lot_code}/complete (WHS-06).
    version: CAS version from WarehouseLotDetail.version.
    no_more_inbound_confirmed: MUST be True — explicit WHS acknowledgement.
    completion_note: optional close note, max 1000 chars, XSS-sanitized (NFR-12).
    idempotency_key: optional dedup key, max 80 chars (NFR-05).
    """
    version: int = Field(..., ge=1, description="CAS version từ WarehouseLotDetail.version")
    no_more_inbound_confirmed: bool = Field(
        ...,
        description="Phải là True — xác nhận WHS không còn đợt nhận hàng tiếp theo",
    )
    completion_note: Optional[str] = Field(
        default=None,
        max_length=1000,
        description="Ghi chú kết thúc, tối đa 1.000 ký tự (NFR-12)",
    )
    idempotency_key: Optional[str] = Field(
        default=None,
        max_length=80,
        description="Khóa chống gửi lặp; nếu trùng với lần trước → replay",
    )

    @field_validator("no_more_inbound_confirmed")
    @classmethod
    def must_be_confirmed(cls, v: bool) -> bool:
        if not v:
            raise ValueError(
                "Bạn phải xác nhận không còn đợt nhận hàng tiếp theo để kết thúc dịch vụ kho."
            )
        return v

    @field_validator("completion_note")
    @classmethod
    def sanitize_note(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        return _clean_safe_text(cleaned, field_label="Ghi chú kết thúc", min_len=0, max_len=1000)

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency_key(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        if len(cleaned) > 80:
            raise ValueError("Khóa chống lặp không được vượt quá 80 ký tự.")
        return cleaned
