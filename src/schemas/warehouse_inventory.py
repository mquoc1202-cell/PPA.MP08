from datetime import date
import re
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, field_validator, model_validator

from src.schemas.warehouse import (
    WarehouseLotAuditItem,
    WarehouseLotLineItem,
    WarehouseUnitTotalItem,
)
from src.services.service_request_service import ServiceRequestService

_DANGEROUS_HTML_RE = re.compile(
    r"<\s*script|</\s*script|javascript:|on\w+\s*=|<[^>]+>",
    re.IGNORECASE,
)
_VALID_LOT_STATUSES = {"WAITING_RECEIPT", "IN_STORAGE", "COMPLETED", "CANCELLED"}

AGE_DISCLAIMER = (
    "Lưu ý: Số ngày lưu hiển thị là tuổi lưu kho của lô (lot age) tính theo ngày lịch "
    "từ lần nhập đầu tiên cho lô đang còn tồn; đây KHÔNG phải tuổi từng kiện hàng riêng lẻ "
    "và KHÔNG phải cơ sở tự động tính phí theo quy tắc FIFO."
)


def _clean_filter_text(
    val: Optional[str], *, field_label: str, max_len: int, upper: bool = False
) -> Optional[str]:
    if val is None:
        return None
    raw = val.strip()
    if not raw:
        return None
    if _DANGEROUS_HTML_RE.search(raw):
        raise ValueError(f"{field_label} chứa nội dung không an toàn (NFR-12).")
    cleaned = ServiceRequestService.sanitize_plain_text(raw) or ""
    cleaned = cleaned.strip()
    if not cleaned:
        return None
    if len(cleaned) > max_len:
        raise ValueError(f"{field_label} tối đa {max_len} ký tự.")
    return cleaned.upper() if upper else cleaned


class WarehouseInventoryFilter(BaseModel):
    """Multi-criteria search filter for WHS-04 inventory lookup."""

    lot_code: Optional[str] = Field(default=None, max_length=30)
    customer_query: Optional[str] = Field(default=None, max_length=120)
    inbound_from: Optional[date] = None
    inbound_to: Optional[date] = None
    status: Optional[str] = Field(default=None, max_length=20)
    transport_order_code: Optional[str] = Field(default=None, max_length=50)
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=15, ge=1, le=50)

    @field_validator("lot_code")
    @classmethod
    def validate_lot_code(cls, v: Optional[str]) -> Optional[str]:
        return _clean_filter_text(v, field_label="Mã lô", max_len=30, upper=True)

    @field_validator("customer_query")
    @classmethod
    def validate_customer_query(cls, v: Optional[str]) -> Optional[str]:
        return _clean_filter_text(v, field_label="Khách hàng", max_len=120, upper=False)

    @field_validator("transport_order_code")
    @classmethod
    def validate_transport_code(cls, v: Optional[str]) -> Optional[str]:
        return _clean_filter_text(
            v, field_label="Đơn vận tải liên kết", max_len=50, upper=True
        )

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = _clean_filter_text(
            v, field_label="Trạng thái lô", max_len=20, upper=True
        )
        if cleaned is None:
            return None
        if cleaned not in _VALID_LOT_STATUSES:
            raise ValueError(
                f"Trạng thái lô không hợp lệ: '{cleaned}'. Chỉ chấp nhận WAITING_RECEIPT, IN_STORAGE, COMPLETED, CANCELLED."
            )
        return cleaned

    @model_validator(mode="after")
    def validate_date_range(self):
        if self.inbound_from and self.inbound_to and self.inbound_from > self.inbound_to:
            raise ValueError(
                "Khoảng ngày nhập không hợp lệ: 'Từ ngày' không được lớn hơn 'Đến ngày'."
            )
        return self


class WarehouseInventorySummaryItem(BaseModel):
    """Summary item for WHS-04 paginated inventory lookup."""

    id: int
    lot_code: str
    order_code: Optional[str] = None
    order_status: Optional[str] = None
    status: str
    customer_name: str
    customer_code: Optional[str] = None
    first_inbound_display: Optional[str] = None
    first_inbound_date_display: Optional[str] = None
    has_current_stock: bool = False
    lot_age_days: Optional[int] = None
    lot_age_label: str
    linked_transport_codes: List[str] = Field(default_factory=list)
    unit_totals: List[WarehouseUnitTotalItem] = Field(default_factory=list)
    inbound_count: int = 0
    outbound_count: int = 0


class WarehouseDocumentLedgerItem(BaseModel):
    """Unified chronological voucher item (GRN inbound / GIN outbound / ADJ adjustment)."""

    doc_type: Literal["INBOUND", "OUTBOUND", "ADJUSTMENT"]
    receipt_code: str
    status: str
    occurred_at_display: str
    counterparty_summary: str
    linked_transport_order_code: Optional[str] = None
    is_transport_link_locked: bool = False
    total_lines: int = 0
    created_by_username: str
    confirmed_by_username: Optional[str] = None
    confirmed_at_display: Optional[str] = None
    detail_url: str
    stock_delta_display: Optional[str] = None
    source_receipt_code: Optional[str] = None


class WarehouseLinkedOutboundRef(BaseModel):
    """Single outbound release reference linked to a FREIGHT order."""

    receipt_code: str
    status: str
    issued_at_display: str
    total_lines: int = 0
    is_link_locked: bool = False
    detail_url: str


class WarehouseTransportLinkageItem(BaseModel):
    """Least-privilege coordination view between a lot's outbound releases and a FREIGHT order."""

    transport_order_code: str
    trip_reference_code: Optional[str] = None
    transport_order_status: str
    trip_status: Optional[str] = None
    dsp_independent_status_label: str
    pickup_address: Optional[str] = None
    delivery_address: Optional[str] = None
    expected_schedule_display: str
    outbound_receipts: List[WarehouseLinkedOutboundRef] = Field(default_factory=list)
    coordination_note: str = (
        "WHS xác nhận xuất kho và DSP xác nhận nhận hàng vận tải bằng các bước kiểm tra độc lập; "
        "không tự động phân xe hoặc thay đổi trạng thái chuyến."
    )


class WarehouseInventoryDetail(WarehouseInventorySummaryItem):
    """Full WHS-04 lot inventory, aging, document ledger, and transport linkage view."""

    expected_inbound_display: str
    expected_outbound_display: str
    storage_requirements: Optional[str] = None
    handling_notes: Optional[str] = None
    age_disclaimer: str = AGE_DISCLAIMER
    lines: List[WarehouseLotLineItem] = Field(default_factory=list)
    document_ledger: List[WarehouseDocumentLedgerItem] = Field(default_factory=list)
    transport_linkages: List[WarehouseTransportLinkageItem] = Field(default_factory=list)
    audit_logs: List[WarehouseLotAuditItem] = Field(default_factory=list)
