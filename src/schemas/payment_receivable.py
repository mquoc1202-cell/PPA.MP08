from datetime import date
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, field_validator

from src.schemas.payment_transaction import PaymentTransactionItem, _clean_safe_text
from src.schemas.service_order import ServiceOrderAuditItem, ServiceOrderLineItem


class ReceivableReferenceQuoteItem(BaseModel):
    """Non-effective quote on the same ServiceRequest explicitly excluded from receivable total (BR-13)."""

    quote_code: str
    version_number: int
    status: str
    total_amount_vnd: int
    exclusion_reason: str


class ReceivableSurchargeBreakdownItem(BaseModel):
    """Surcharge line breakdown showing whether it contributes to total_receivable_vnd."""

    surcharge_code: str
    reason: str
    amount_vnd: int
    status: str
    included_in_receivable: bool
    requested_by_username: str
    requested_at_display: str
    reviewed_by_username: Optional[str] = None
    reviewed_at_display: Optional[str] = None


class CancellationExceptionItem(BaseModel):
    """FIN-approved exceptional financial obligation linked to a CANCELLED order (FR-008)."""

    id: int
    exception_code: str
    order_code: str
    amount_vnd: int
    status: str
    reason: str
    reference_note: Optional[str] = None
    approved_by_username: str
    approved_at_display: str
    idempotent_replay: bool = False


class CreateCancellationExceptionRequest(BaseModel):
    """
    Input payload for FIN creating & approving an exceptional financial obligation on a CANCELLED order.
    Canonical constraints cited from specs/033-payment-receivable-determination/data-model.md:
    - CreateCancellationExceptionRequest.amount_vnd: positive integer VND (> 0)
    - CreateCancellationExceptionRequest.reason: 3..1000 chars, NFR-12 XSS sanitized
    - CreateCancellationExceptionRequest.reference_note: optional <= 500 chars, NFR-12 XSS sanitized
    - CreateCancellationExceptionRequest.idempotency_key: optional <= 80 chars (NFR-05)
    """

    amount_vnd: int = Field(..., gt=0, le=100_000_000_000)
    reason: str = Field(..., min_length=3, max_length=1000)
    reference_note: Optional[str] = Field(default=None, max_length=500)
    idempotency_key: Optional[str] = Field(default=None, max_length=80)

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, v: str) -> str:
        return _clean_safe_text(v, field_label="Lý do nghĩa vụ ngoại lệ", min_len=3, max_len=1000)

    @field_validator("reference_note")
    @classmethod
    def validate_reference_note(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        return _clean_safe_text(
            cleaned, field_label="Tham chiếu biên bản ngoại lệ", min_len=1, max_len=500
        )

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


class UpdatePaymentDueDateRequest(BaseModel):
    """
    Input payload for SAL/FIN updating ServiceOrder.payment_due_date with audit trail (PAY-04).
    Canonical constraints cited from specs/036-payment-debt-history-lookup/data-model.md (§2.1):
    - UpdatePaymentDueDateRequest.payment_due_date: date
    - UpdatePaymentDueDateRequest.reason: 3..500 chars, NFR-12 XSS sanitized
    - UpdatePaymentDueDateRequest.version: >= 1 optimistic concurrency version
    - UpdatePaymentDueDateRequest.idempotency_key: optional <= 80 chars (NFR-05)
    """

    payment_due_date: date
    reason: str = Field(..., min_length=3, max_length=500)
    version: int = Field(..., ge=1)
    idempotency_key: Optional[str] = Field(default=None, max_length=80)

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, v: str) -> str:
        return _clean_safe_text(
            v,
            field_label="Lý do cập nhật ngày đến hạn",
            min_len=3,
            max_len=500,
        )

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


class DueDateChangeItem(BaseModel):
    """Immutable audit item for a ServiceOrder payment due date change (PAY-04 / BR-17)."""

    id: int
    order_code: str
    previous_due_date_display: str
    new_due_date_display: str
    was_overdue_before: bool = False
    remaining_amount_snapshot_vnd: int = 0
    reason: str
    updated_by_username: str
    updated_by_role: str
    created_at_display: str
    idempotent_replay: bool = False


class ReceivableSummaryItem(BaseModel):
    """Receivable determination summary row for FIN / SAL / MGR list view (PAY-01 / PAY-04)."""

    order_code: str
    customer_id: int = 0
    service_type: str
    order_status: str
    operational_status: str
    snapshot_customer_code: str
    snapshot_customer_name: str
    locked_quote_code: str
    locked_amount_vnd: int
    approved_surcharges_vnd: int
    pending_surcharges_count: int
    total_receivable_vnd: int
    collected_amount_vnd: int
    remaining_amount_vnd: int
    payment_status: Literal["UNPAID", "PARTIALLY_PAID", "PAID", "NOT_APPLICABLE"]
    payment_due_date_display: str
    payment_due_date_iso: str = ""
    is_payment_overdue: bool
    is_receivable_active: bool
    exception_obligations_count: int = 0
    exception_total_vnd: int = 0


class ReceivableAggregateTotals(BaseModel):
    """Aggregate receivable KPIs calculated strictly over active (non-cancelled) filtered orders."""

    active_order_count: int = 0
    total_receivable_vnd: int = 0
    total_collected_vnd: int = 0
    total_remaining_vnd: int = 0
    unpaid_count: int = 0
    partially_paid_count: int = 0
    paid_count: int = 0
    overdue_count: int = 0
    overdue_remaining_vnd: int = 0
    snapshot_at_display: str = ""


class ReceivableDetail(ReceivableSummaryItem):
    """Full receivable determination & debt lookup detail for a single ServiceOrder (FIN / SAL / MGR)."""

    version: int = 1
    locked_quote_version: int
    confirmed_by_username: str
    confirmed_at_display: str
    cancelled_at_display: Optional[str] = None
    cancellation_reason: Optional[str] = None
    locked_quote_lines: List[ServiceOrderLineItem] = Field(default_factory=list)
    approved_surcharges: List[ReceivableSurchargeBreakdownItem] = Field(default_factory=list)
    non_approved_surcharges: List[ReceivableSurchargeBreakdownItem] = Field(default_factory=list)
    reference_other_quotes: List[ReceivableReferenceQuoteItem] = Field(default_factory=list)
    exception_obligations: List[CancellationExceptionItem] = Field(default_factory=list)
    payment_transactions: List[PaymentTransactionItem] = Field(default_factory=list)
    due_date_history: List[DueDateChangeItem] = Field(default_factory=list)
    can_edit_pricing_sources: bool = False
    can_create_cancellation_exception: bool = False
    can_record_payment: bool = False
    can_update_due_date: bool = False
    audit_logs: List[ServiceOrderAuditItem] = Field(default_factory=list)


class ReceivableCoordinationItem(BaseModel):
    """
    Minimal operational coordination projection for DSP (FREIGHT/RENTAL) and WHS (WAREHOUSE).
    Strictly excludes monetary totals, locked quote lines, surcharge amounts, and exceptions (FR-009 / NFR-01).
    """

    order_code: str
    service_type: str
    order_status: str
    operational_status: str
    snapshot_customer_name: str
    payment_status: Literal["UNPAID", "PARTIALLY_PAID", "PAID", "NOT_APPLICABLE"]
    payment_due_date_display: str
    is_payment_overdue: bool
    has_pending_surcharges: bool
    pending_surcharges_count: int
    coordination_note: str
