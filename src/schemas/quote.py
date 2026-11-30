from datetime import date
from decimal import Decimal, InvalidOperation
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator


class QuoteLineInput(BaseModel):
    """
    Input fee line DTO preserving Decimal arithmetic for BR-03.
    Cites data-model.md QuoteLineInput.description, .unit, .quantity, .unit_price_vnd, .notes.
    """

    description: str = Field(..., min_length=1, max_length=300)
    unit: str = Field(..., min_length=1, max_length=50)
    quantity: Decimal
    unit_price_vnd: int = Field(..., ge=0)
    notes: Optional[str] = Field(default=None, max_length=500)

    @field_validator("quantity", mode="before")
    @classmethod
    def _coerce_decimal_quantity(cls, v):
        if isinstance(v, bool) or v is None:
            raise ValueError("Số lượng dòng phí phải lớn hơn 0.")
        try:
            d = Decimal(str(v).strip())
        except (InvalidOperation, ValueError) as exc:
            raise ValueError("Số lượng dòng phí phải là số thập phân hợp lệ lớn hơn 0.") from exc
        if d <= Decimal("0"):
            raise ValueError("Số lượng dòng phí phải lớn hơn 0 (BR-03).")
        return d


class QuoteCreateRequest(BaseModel):
    """
    Input payload for creating a DRAFT quotation from a clarified/quoting request.
    Cites data-model.md QuoteCreateRequest.request_code, .scope_summary,
    .expected_schedule_summary, .valid_until, .conditions, .internal_notes, .lines.
    """

    request_code: str = Field(..., min_length=3, max_length=30)
    scope_summary: str = Field(..., min_length=3, max_length=1000)
    expected_schedule_summary: str = Field(..., min_length=3, max_length=300)
    valid_until: date
    conditions: str = Field(..., min_length=3, max_length=2000)
    internal_notes: Optional[str] = Field(default=None, max_length=2000)
    lines: List[QuoteLineInput] = Field(..., min_length=1)


class QuoteDraftUpdateRequest(BaseModel):
    """
    Input payload for editing an existing DRAFT quotation (optimistic version lock).
    Cites data-model.md QuoteDraftUpdateRequest.version, .lines.
    """

    version: int = Field(..., ge=1)
    scope_summary: str = Field(..., min_length=3, max_length=1000)
    expected_schedule_summary: str = Field(..., min_length=3, max_length=300)
    valid_until: date
    conditions: str = Field(..., min_length=3, max_length=2000)
    internal_notes: Optional[str] = Field(default=None, max_length=2000)
    lines: List[QuoteLineInput] = Field(..., min_length=1)


class QuoteIssueRequest(BaseModel):
    """Cites data-model.md QuoteIssueRequest.version."""

    version: int = Field(..., ge=1)


class QuoteLineOutput(BaseModel):
    id: int
    line_order: int
    description: str
    unit: str
    quantity: str
    unit_price_vnd: int
    line_amount_vnd: int
    notes: Optional[str] = None


class QuoteAuditItem(BaseModel):
    id: int
    action: str
    previous_status: Optional[str] = None
    new_status: str
    total_amount_vnd: int
    actor_username: str
    change_summary: Optional[str] = None
    created_at_display: str


class QuoteFeedbackItem(BaseModel):
    """Cites data-model.md QuoteFeedbackItem."""

    id: int
    outcome: str
    contact_channel: str
    actual_feedback_at_display: str
    recorded_at_display: str
    feedback_content: Optional[str] = None
    has_evidence: bool = False
    evidence_original_name: Optional[str] = None
    evidence_size_bytes: Optional[int] = None
    recorded_by_username: str


class QuoteSummaryItem(BaseModel):
    id: int
    quote_code: str
    version_number: int
    parent_quote_id: Optional[int] = None
    parent_quote_code: Optional[str] = None
    request_code: str
    customer_code: str
    customer_name: str
    service_type: str
    status: str
    effective_status: str
    is_expired: bool
    total_amount_vnd: int
    valid_until_display: str
    created_by_username: str
    created_at_display: str


class QuoteDetail(QuoteSummaryItem):
    customer_contact_name: str
    customer_phone: str
    customer_email: Optional[str] = None
    scope_summary: str
    expected_schedule_summary: str
    valid_until_iso: str
    conditions: str
    internal_notes: Optional[str] = None
    tax_notice: str
    version: int
    issued_by_username: Optional[str] = None
    issued_at_display: Optional[str] = None
    can_revise: bool = False
    can_record_feedback: bool = False
    can_confirm_order: bool = False
    order_code: Optional[str] = None
    feedback: Optional[QuoteFeedbackItem] = None
    lines: List[QuoteLineOutput] = Field(default_factory=list)
    version_history: List[QuoteSummaryItem] = Field(default_factory=list)
    audit_logs: List[QuoteAuditItem] = Field(default_factory=list)
