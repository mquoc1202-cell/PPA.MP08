from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


class OrderCancellationProposalRequest(BaseModel):
    """
    Input payload for SAL to submit a pre-execution cancellation proposal (TPL-SAL-002).
    Cites data-model.md:
    - OrderCancellationProposalRequest.reason: String (5..500 chars)
    - OrderCancellationProposalRequest.impact_summary: Optional[String] (<= 500 chars)
    """

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(..., min_length=5, max_length=500)
    impact_summary: Optional[str] = Field(default=None, max_length=500)

    @field_validator("reason")
    @classmethod
    def validate_reason_trimmed(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if len(cleaned) < 5:
            raise ValueError("Lý do đề xuất hủy đơn phải có ít nhất 5 ký tự.")
        return cleaned

    @field_validator("impact_summary")
    @classmethod
    def normalize_impact(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None


class OrderCancellationConfirmRequest(BaseModel):
    """
    Input payload for MGR to atomically cancel an eligible ServiceOrder before execution.
    Cites data-model.md:
    - OrderCancellationConfirmRequest.reason: String (5..500 chars)
    - OrderCancellationConfirmRequest.version: Integer (>= 1)
    """

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(..., min_length=5, max_length=500)
    version: int = Field(..., ge=1)

    @field_validator("reason")
    @classmethod
    def validate_reason_trimmed(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if len(cleaned) < 5:
            raise ValueError("Lý do hủy đơn bắt buộc phải có ít nhất 5 ký tự (NFR-12).")
        return cleaned


class OrderCancellationRejectRequest(BaseModel):
    """
    Input payload for MGR to reject a pending cancellation proposal.
    Cites data-model.md:
    - OrderCancellationRejectRequest.review_notes: String (5..500 chars)
    - OrderCancellationRejectRequest.version: Integer (>= 1)
    """

    model_config = ConfigDict(extra="forbid")

    review_notes: str = Field(..., min_length=5, max_length=500)
    version: int = Field(..., ge=1)

    @field_validator("review_notes")
    @classmethod
    def validate_notes_trimmed(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if len(cleaned) < 5:
            raise ValueError("Ghi chú từ chối đề xuất hủy đơn phải có ít nhất 5 ký tự.")
        return cleaned


class OrderCancellationRequestItem(BaseModel):
    """
    DTO representing a ServiceOrderCancellationRequest item.
    Cites data-model.md OrderCancellationRequestItem fields.
    """

    id: int
    cancellation_code: str
    order_code: str
    status: Literal["PENDING_REVIEW", "EXECUTED", "REJECTED"]
    reason: str
    impact_summary: Optional[str] = None
    requested_by_username: str
    requested_at_display: str
    reviewed_by_username: Optional[str] = None
    review_notes: Optional[str] = None
    reviewed_at_display: Optional[str] = None
    version: int
