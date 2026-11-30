import re
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, field_validator

from src.services.service_request_service import ServiceRequestService

CustomerTypeLiteral = Literal["INDIVIDUAL", "BUSINESS"]
CustomerStatusLiteral = Literal["ACTIVE", "INACTIVE"]

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_DANGEROUS_PLAIN_RE = re.compile(r"<\s*/?\s*script|javascript:|onerror\s*=|onload\s*=|<[^>]+>", re.IGNORECASE)


def _clean_plain_text(value: Optional[str], field_label: str, *, required: bool, max_len: int) -> Optional[str]:
    if value is None:
        if required:
            raise ValueError(f"Vui lòng nhập {field_label}.")
        return None
    raw = str(value).strip()
    if not raw:
        if required:
            raise ValueError(f"Vui lòng nhập {field_label}.")
        return None
    if _DANGEROUS_PLAIN_RE.search(raw):
        raise ValueError(f"{field_label} chứa ký tự HTML hoặc mã kịch bản không được phép (NFR-12).")
    cleaned = ServiceRequestService.sanitize_plain_text(raw)
    if not cleaned and required:
        raise ValueError(f"Vui lòng nhập {field_label}.")
    if len(cleaned) > max_len:
        raise ValueError(f"{field_label} tối đa {max_len} ký tự.")
    return cleaned


class _CustomerPayloadBase(BaseModel):
    customer_type: CustomerTypeLiteral
    name: str = Field(..., min_length=1, max_length=200)
    contact_name: str = Field(..., min_length=1, max_length=200)
    phone: str = Field(..., min_length=8, max_length=30)
    email: Optional[str] = Field(default=None, max_length=200)
    address: Optional[str] = Field(default=None, max_length=300)
    notes: Optional[str] = Field(default=None, max_length=2000)
    confirm_separate_creation: bool = False
    separate_creation_reason: Optional[str] = Field(default=None, max_length=500)

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        res = _clean_plain_text(v, "tên khách hàng", required=True, max_len=200)
        assert res is not None
        return res

    @field_validator("contact_name")
    @classmethod
    def validate_contact_name(cls, v: str) -> str:
        res = _clean_plain_text(v, "người liên hệ", required=True, max_len=200)
        assert res is not None
        return res

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        # Delegate format check to ServiceRequestService.normalize_phone
        ServiceRequestService.normalize_phone(v)
        return v.strip()

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: Optional[str]) -> Optional[str]:
        cleaned = _clean_plain_text(v, "email", required=False, max_len=200)
        if not cleaned:
            return None
        lowered = cleaned.lower()
        if not _EMAIL_RE.match(lowered):
            raise ValueError("Email liên hệ không đúng định dạng hợp lệ.")
        return lowered

    @field_validator("address")
    @classmethod
    def validate_address(cls, v: Optional[str]) -> Optional[str]:
        return _clean_plain_text(v, "địa chỉ", required=False, max_len=300)

    @field_validator("notes")
    @classmethod
    def validate_notes(cls, v: Optional[str]) -> Optional[str]:
        return _clean_plain_text(v, "ghi chú", required=False, max_len=2000)

    @field_validator("separate_creation_reason")
    @classmethod
    def validate_separate_reason(cls, v: Optional[str]) -> Optional[str]:
        return _clean_plain_text(v, "lý do tạo riêng", required=False, max_len=500)


class CustomerCreateRequest(_CustomerPayloadBase):
    """
    Input payload for creating Customer (SAL-01).
    Cites data-model.md CustomerCreateRequest.customer_type, .name, .contact_name,
    .phone, .email, .address, .notes, .confirm_separate_creation, .separate_creation_reason.
    """


class CustomerUpdateRequest(_CustomerPayloadBase):
    """
    Input payload for updating Customer with optimistic version check (SAL-01).
    Cites data-model.md CustomerUpdateRequest.version.
    """

    version: int = Field(..., ge=1)


class CustomerStatusRequest(BaseModel):
    """
    Input payload for changing Customer ACTIVE/INACTIVE status (BR-16 / BR-17).
    Cites data-model.md CustomerStatusRequest.status and CustomerStatusRequest.reason.
    """

    status: CustomerStatusLiteral
    reason: str = Field(..., min_length=3, max_length=500)

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, v: str) -> str:
        cleaned = _clean_plain_text(v, "lý do thay đổi trạng thái", required=True, max_len=500)
        assert cleaned is not None
        if len(cleaned) < 3:
            raise ValueError("Lý do thay đổi trạng thái phải dài tối thiểu 3 ký tự.")
        return cleaned


class DuplicateCustomerCandidate(BaseModel):
    """Candidate profile matched on normalized phone or email (no auto-merge)."""

    id: int
    customer_code: str
    customer_type: str
    name: str
    contact_name: str
    phone_normalized: str
    email: Optional[str] = None
    status: str
    match_reason: str


class CustomerRelatedRequestItem(BaseModel):
    """Related ServiceRequest summary shown inside Customer detail view."""

    request_code: str
    source: str
    service_type: str
    status: str
    order_code: Optional[str] = None
    created_at_display: str


class CustomerRelatedOrderItem(BaseModel):
    """Related OrderCustomerSnapshot summary shown inside Customer detail view."""

    order_code: str
    service_type: str
    order_status: str
    snapshot_customer_name: str
    snapshot_contact_name: str
    snapshot_phone: str
    created_at_display: str


class CustomerAuditItem(BaseModel):
    """BR-17 immutable CustomerAuditLog output DTO."""

    id: int
    action: str
    previous_status: Optional[str] = None
    new_status: str
    actor_username: str
    reason: Optional[str] = None
    change_summary: Optional[str] = None
    created_at_display: str


class CustomerSummary(BaseModel):
    """Summary customer representation for list and search results."""

    id: int
    customer_code: str
    customer_type: str
    name: str
    contact_name: str
    phone_raw: str
    phone_normalized: str
    email: Optional[str] = None
    address: Optional[str] = None
    status: str
    version: int
    updated_at_display: str


class CustomerDetail(CustomerSummary):
    """Full SAL/MGR customer profile view including related requests/orders and BR-17 audit trail."""

    notes: Optional[str] = None
    updated_by_username: Optional[str] = None
    created_at_display: str
    related_requests: List[CustomerRelatedRequestItem] = Field(default_factory=list)
    related_orders: List[CustomerRelatedOrderItem] = Field(default_factory=list)
    audit_logs: List[CustomerAuditItem] = Field(default_factory=list)
