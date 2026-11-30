from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

from src.schemas.quote import QuoteSummaryItem
from src.schemas.sales_assignment import AssignmentLogItem, CommunicationLogItem
from src.schemas.service_request import RequestLotLineInput, RequestLotLineOutput

ServiceTypeLiteral = Literal["FREIGHT", "RENTAL", "WAREHOUSE"]
ChannelLiteral = Literal["PHONE", "EMAIL", "MEETING", "OTHER"]
TransitionStatusLiteral = Literal["CLARIFYING", "QUOTING", "CLOSED_LOST"]


class InternalServiceRequestCreate(BaseModel):
    """
    Input payload for SAL-02 INTERNAL service request creation (same service validations as PUB-02).
    Cites data-model.md InternalServiceRequestCreate, ServiceRequest.customer_id, ServiceRequest.linked_from_request_id.
    """

    service_type: ServiceTypeLiteral
    customer_name: str = Field(..., min_length=1, max_length=200)
    contact_name: str = Field(..., min_length=1, max_length=200)
    phone: str = Field(..., min_length=8, max_length=30)
    email: Optional[str] = Field(default=None, max_length=200)
    notes: Optional[str] = Field(default=None, max_length=2000)
    submission_key: Optional[str] = Field(default=None, max_length=64)
    customer_id: Optional[int] = Field(default=None, ge=1)
    linked_from_request_id: Optional[int] = Field(default=None, ge=1)
    issue_lookup_token: bool = True

    # FREIGHT
    pickup_location: Optional[str] = Field(default=None, max_length=300)
    dropoff_location: Optional[str] = Field(default=None, max_length=300)
    cargo_description: Optional[str] = Field(default=None, max_length=500)
    estimated_weight_kg: Optional[float] = None
    expected_pickup_time: Optional[str] = None
    estimated_volume: Optional[str] = Field(default=None, max_length=100)
    preservation_notes: Optional[str] = Field(default=None, max_length=500)

    # RENTAL
    desired_vehicle_type: Optional[str] = Field(default=None, max_length=150)
    expected_start_time: Optional[str] = None
    expected_end_time: Optional[str] = None
    rental_purpose: Optional[str] = Field(default=None, max_length=500)

    # WAREHOUSE
    expected_inbound_time: Optional[str] = None
    expected_outbound_time: Optional[str] = None
    lot_lines: List[RequestLotLineInput] = Field(default_factory=list)


class AttachCustomerRequest(BaseModel):
    """Cites data-model.md AttachCustomerRequest.customer_id and AttachCustomerRequest.version."""

    customer_id: int = Field(..., ge=1)
    version: int = Field(..., ge=1)


class AddClarificationRequest(BaseModel):
    """
    Cites data-model.md AddClarificationRequest.contact_channel, .summary,
    .supplemental_details, .version.
    """

    contact_channel: ChannelLiteral = "PHONE"
    summary: str = Field(..., min_length=3, max_length=1000)
    supplemental_details: Optional[Dict[str, Any]] = None
    version: int = Field(..., ge=1)


class TransitionRequestStatusPayload(BaseModel):
    """
    Cites data-model.md TransitionRequestStatusPayload.target_status, .reason, .version.
    """

    target_status: TransitionStatusLiteral
    reason: Optional[str] = Field(default=None, max_length=500)
    version: int = Field(..., ge=1)


class VerifiedTokenReissueRequest(BaseModel):
    """
    Mandatory manual verification payload for SAL-02 token re-issuance (NFR-03).
    Cites data-model.md VerifiedTokenReissueRequest.verification_method & .reason.
    """

    verification_method: str = Field(..., min_length=3, max_length=200)
    reason: str = Field(..., min_length=3, max_length=500)


class SalesRequestClarificationItem(BaseModel):
    id: int
    contact_channel: str
    summary: str
    supplemental_details: Dict[str, Any] = Field(default_factory=dict)
    actor_username: str
    created_at_display: str


class SalesRequestAuditItem(BaseModel):
    id: int
    action: str
    previous_status: Optional[str] = None
    new_status: str
    actor_username: str
    reason: Optional[str] = None
    change_summary: Optional[str] = None
    created_at_display: str


class SalesRequestInboxItem(BaseModel):
    """Inbox row citing data-model.md SalesRequestInboxItem."""

    id: int
    request_code: str
    source: str
    service_type: str
    status: str
    customer_name: str
    contact_name: str
    phone_normalized: str
    attached_customer_code: Optional[str] = None
    assigned_username: Optional[str] = None
    created_at_display: str


class SalesRequestDetail(SalesRequestInboxItem):
    """Full SAL/MGR request detail keeping original WEBSITE submission strictly immutable."""

    email: Optional[str] = None
    notes: Optional[str] = None
    order_code: Optional[str] = None
    closed_reason: Optional[str] = None
    linked_from_request_code: Optional[str] = None
    version: int
    original_service_details: Dict[str, Any] = Field(default_factory=dict)
    effective_service_details: Dict[str, Any] = Field(default_factory=dict)
    lot_lines: List[RequestLotLineOutput] = Field(default_factory=list)
    attached_customer_id: Optional[int] = None
    attached_customer_name: Optional[str] = None
    attached_customer_status: Optional[str] = None
    assigned_user_id: Optional[int] = None
    assigned_full_name: Optional[str] = None
    active_token_status: str
    clarifications: List[SalesRequestClarificationItem] = Field(default_factory=list)
    communication_logs: List[CommunicationLogItem] = Field(default_factory=list)
    assignment_logs: List[AssignmentLogItem] = Field(default_factory=list)
    quotes: List[QuoteSummaryItem] = Field(default_factory=list)
    audit_logs: List[SalesRequestAuditItem] = Field(default_factory=list)
    issued_lookup_token: Optional[str] = None
