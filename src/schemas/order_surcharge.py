from typing import Literal, Optional
from pydantic import BaseModel, Field


class SurchargeCreateRequest(BaseModel):
    """
    Input payload for proposing an order surcharge (SAL-08).
    Cites data-model.md SurchargeCreateRequest.reason, .amount_vnd, .notes.
    """

    reason: str = Field(..., min_length=3, max_length=500)
    amount_vnd: int = Field(..., gt=0)
    notes: Optional[str] = Field(default=None, max_length=1000)


class SurchargeDecisionRequest(BaseModel):
    """
    Input payload for MGR approval/rejection of a PENDING surcharge (SAL-08).
    Cites data-model.md SurchargeDecisionRequest.decision, .review_notes, .version.
    """

    decision: Literal["APPROVED", "REJECTED"]
    review_notes: Optional[str] = Field(default=None, max_length=500)
    version: int = Field(..., ge=1)


class OrderSurchargeItem(BaseModel):
    """Cites data-model.md OrderSurchargeItem fields."""

    id: int
    surcharge_code: str
    order_code: str
    service_type: str
    reason: str
    amount_vnd: int
    notes: Optional[str] = None
    status: str
    evidence_original_name: str
    evidence_size_bytes: int
    requested_by_username: str
    requested_by_role: str
    requested_at_display: str
    reviewed_by_username: Optional[str] = None
    review_notes: Optional[str] = None
    reviewed_at_display: Optional[str] = None
    version: int
    can_review: bool = False
    can_download_evidence: bool = True
