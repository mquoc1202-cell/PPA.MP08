from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class RequestLotLineInput(BaseModel):
    """Warehouse lot line input citing data-model.md RequestLotLine.item_description, counting_unit, quantity."""

    item_description: Optional[str] = Field(default=None, max_length=200)
    counting_unit: str = Field(..., min_length=1, max_length=30)
    quantity: int = Field(..., gt=0)


class RequestLotLineOutput(BaseModel):
    """Read-only warehouse lot line output for confirmation receipt."""

    item_description: Optional[str] = None
    counting_unit: str
    quantity: int


class PublicServiceRequestCreate(BaseModel):
    """
    Request payload schema for PUB-02 (both REST API and validated SSR intake).
    Canonical constraints cited from data-model.md:
    - ServiceRequest.service_type, customer_name, contact_name, phone_raw/phone_normalized,
      email, notes, consent_accepted, submission_key, service_details_json
    - RequestLotLine.item_description, counting_unit, quantity
    """

    service_type: str = Field(..., description="FREIGHT | RENTAL | WAREHOUSE")
    customer_name: str = Field(..., min_length=1, max_length=200)
    contact_name: str = Field(..., min_length=1, max_length=200)
    phone: str = Field(..., min_length=1, max_length=30)
    email: Optional[str] = Field(default=None, max_length=200)
    notes: Optional[str] = Field(default=None, max_length=2000)
    consent_accepted: bool = Field(...)
    submission_key: str = Field(..., min_length=8, max_length=64)

    # FREIGHT fields
    pickup_location: Optional[str] = Field(default=None, max_length=200)
    dropoff_location: Optional[str] = Field(default=None, max_length=200)
    cargo_description: Optional[str] = Field(default=None, max_length=500)
    estimated_weight_kg: Optional[float] = Field(default=None)
    expected_pickup_time: Optional[str] = Field(default=None)
    estimated_volume: Optional[str] = Field(default=None, max_length=100)
    preservation_notes: Optional[str] = Field(default=None, max_length=500)

    # RENTAL fields
    desired_vehicle_type: Optional[str] = Field(default=None, max_length=200)
    expected_start_time: Optional[str] = Field(default=None)
    expected_end_time: Optional[str] = Field(default=None)
    rental_purpose: Optional[str] = Field(default=None, max_length=500)

    # WAREHOUSE fields
    expected_inbound_time: Optional[str] = Field(default=None)
    expected_outbound_time: Optional[str] = Field(default=None)
    lot_lines: List[RequestLotLineInput] = Field(default_factory=list)


class PublicServiceRequestReceipt(BaseModel):
    """
    Read-only public confirmation DTO (BR-18 compliant).
    Omits ServiceRequest.client_ip and internal primary keys.
    """

    request_code: str
    service_type: str
    service_label: str
    status: str
    status_label: str
    submitted_at_display: str
    customer_name: str
    contact_name: str
    phone_normalized: str
    email: Optional[str] = None
    notes: Optional[str] = None
    service_details: Dict[str, Any] = Field(default_factory=dict)
    lot_lines: List[RequestLotLineOutput] = Field(default_factory=list)
    distinction_notice: str
    is_duplicate_submission: bool = False
    lookup_token: Optional[str] = None
    lookup_token_notice: Optional[str] = None
