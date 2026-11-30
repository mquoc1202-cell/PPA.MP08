from datetime import date
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field
from src.schemas.order_cancellation import OrderCancellationRequestItem
from src.schemas.order_surcharge import OrderSurchargeItem


class ConfirmQuoteOrderRequest(BaseModel):
    """
    Input payload to confirm a valid SENT/ACCEPTED quote into a single ServiceOrder.
    Cites data-model.md ConfirmQuoteOrderRequest fields.
    """

    payment_due_date: date
    quote_version: int = Field(..., ge=1)
    committed_schedule_summary: Optional[str] = Field(default=None, max_length=300)
    contact_channel: Optional[Literal["PHONE", "EMAIL", "MEETING", "OTHER"]] = "EMAIL"
    actual_feedback_at: Optional[str] = None
    feedback_content: Optional[str] = Field(default=None, max_length=2000)
    shipper_name: Optional[str] = Field(default=None, max_length=100)
    shipper_phone: Optional[str] = Field(default=None, max_length=20)
    consignee_name: Optional[str] = Field(default=None, max_length=100)
    consignee_phone: Optional[str] = Field(default=None, max_length=20)


class ServiceOrderContactNoteUpdateRequest(BaseModel):
    """
    Strict SAL-07 payload allowing SAL to update contact notes and TPL-SAL-002 logs only.
    Forbids extra fields (locked_amount_vnd, status, operational_status, etc.).
    Cites data-model.md ServiceOrderContactNoteUpdateRequest fields.
    """

    model_config = ConfigDict(extra="forbid")

    contact_notes: str = Field(..., min_length=1, max_length=2000)
    contact_channel: Literal["PHONE", "EMAIL", "MEETING", "INTERNAL", "OTHER"] = "PHONE"
    entry_type: Literal["CONTACT_NOTE", "CHANGE_COORDINATION"] = "CONTACT_NOTE"
    actual_contact_at: Optional[str] = None
    reason: Optional[str] = Field(default=None, max_length=500)
    impact_summary: Optional[str] = Field(default=None, max_length=500)
    version: int = Field(..., ge=1)


class ServiceOrderLineItem(BaseModel):
    """Cites data-model.md ServiceOrderLineItem."""

    id: int
    line_order: int
    description: str
    unit: str
    quantity: str
    unit_price_vnd: int
    line_amount_vnd: int
    notes: Optional[str] = None


class ServiceOrderAuditItem(BaseModel):
    id: int
    action: str
    previous_status: Optional[str] = None
    new_status: str
    actor_username: str
    reason: Optional[str] = None
    change_summary: Optional[str] = None
    created_at_display: str


class ServiceOrderContactNoteItem(BaseModel):
    """Cites data-model.md ServiceOrderContactNoteItem."""

    id: int
    entry_type: str
    contact_channel: str
    content: str
    reason: Optional[str] = None
    impact_summary: Optional[str] = None
    previous_note_snapshot: Optional[str] = None
    actual_contact_at_display: str
    actor_username: str
    created_at_display: str


class OrderAssignmentSummary(BaseModel):
    """Cites data-model.md OrderAssignmentSummary."""

    operational_record_code: str
    operational_status: str
    assigned_vehicle_plate: Optional[str] = None
    assigned_vehicle_type: Optional[str] = None
    assigned_driver_code: Optional[str] = None
    assigned_driver_name: Optional[str] = None
    assigned_driver_phone: Optional[str] = None
    schedule_summary: Optional[str] = None
    has_open_issues: bool = False
    is_delayed: bool = False
    open_issues_count: int = 0
    warehouse_lines: List[Dict[str, Any]] = Field(default_factory=list)


class OrderMilestoneItem(BaseModel):
    """Cites data-model.md OrderMilestoneItem."""

    stage_code: str
    title: str
    detail: str
    actor_or_source: Optional[str] = None
    occurred_at_display: str
    is_issue_or_delay: bool = False


class OrderFinancialSummary(BaseModel):
    """Cites data-model.md OrderFinancialSummary (BR-13 & SRS 4.3)."""

    locked_amount_vnd: int
    approved_surcharges_vnd: int = 0
    total_receivable_vnd: int
    collected_amount_vnd: int = 0
    remaining_amount_vnd: int
    payment_status: Literal["UNPAID", "PARTIALLY_PAID", "PAID", "NOT_APPLICABLE"]
    payment_due_date_display: str
    is_payment_overdue: bool = False


class ServiceOrderSummaryItem(BaseModel):
    """Cites data-model.md ServiceOrderSummaryItem."""

    id: int
    order_code: str
    service_type: str
    status: str
    operational_status: str
    operational_record_code: str
    request_code: str
    locked_quote_code: str
    locked_quote_version: int
    snapshot_customer_code: str
    snapshot_customer_name: str
    locked_amount_vnd: int
    payment_due_date_display: str
    confirmed_by_username: str
    confirmed_at_display: str
    payment_status: str = "UNPAID"
    total_receivable_vnd: int = 0
    remaining_amount_vnd: int = 0
    is_payment_overdue: bool = False
    has_open_issues: bool = False
    is_delayed: bool = False
    assigned_vehicle_plate: Optional[str] = None
    assigned_driver_name: Optional[str] = None


class ServiceOrderDetail(ServiceOrderSummaryItem):
    """Cites data-model.md ServiceOrderDetail."""

    version: int = 1
    snapshot_contact_name: str
    snapshot_phone: str
    snapshot_email: Optional[str] = None
    snapshot_address: Optional[str] = None
    scope_summary: str
    committed_schedule_summary: str
    conditions: str
    payment_due_date_iso: str
    tax_notice: str
    service_snapshot: Dict[str, Any] = Field(default_factory=dict)
    contact_notes: Optional[str] = None
    contact_updated_by_username: Optional[str] = None
    contact_updated_at_display: Optional[str] = None
    assignment: OrderAssignmentSummary
    financial: OrderFinancialSummary
    milestones: List[OrderMilestoneItem] = Field(default_factory=list)
    contact_history: List[ServiceOrderContactNoteItem] = Field(default_factory=list)
    lines: List[ServiceOrderLineItem] = Field(default_factory=list)
    surcharges: List[OrderSurchargeItem] = Field(default_factory=list)
    pending_surcharges_count: int = 0
    audit_logs: List[ServiceOrderAuditItem] = Field(default_factory=list)
    can_update_contact_notes: bool = False
    can_request_surcharge: bool = False
    change_policy_notice: str = ""
    can_dsp_reschedule_hint: bool = False
    cancelled_by_username: Optional[str] = None
    cancelled_at_display: Optional[str] = None
    cancellation_reason: Optional[str] = None
    cancellation_requests: List[OrderCancellationRequestItem] = Field(default_factory=list)
    can_request_cancellation: bool = False
    can_cancel_order: bool = False
    cancellation_block_reason: Optional[str] = None
    idempotent_replay: bool = False
