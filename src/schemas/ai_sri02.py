from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class DuplicateCandidateItem(BaseModel):
    id: int
    candidate_request_code: str
    candidate_status: str
    candidate_service_type: str
    candidate_customer_name: str
    candidate_phone: str
    similarity_score: float
    match_reasons: List[str] = Field(default_factory=list)
    decision_status: str
    decision_note: Optional[str] = None
    decided_by_username: Optional[str] = None
    decided_at_display: Optional[str] = None
    version: int


class DuplicateCheckResponse(BaseModel):
    request_code: str
    interaction_code: str
    model_name: str
    used_fallback: bool
    status: str
    latency_ms: int
    candidates: List[DuplicateCandidateItem] = Field(default_factory=list)


class DuplicateDecisionInput(BaseModel):
    decision: Literal["CONFIRMED_DUPLICATE", "LINKED_FOLLOWUP", "NOT_DUPLICATE"]
    decision_note: Optional[str] = Field(default=None, max_length=500)
    version: int = Field(..., ge=1)


class DuplicateMetricsResponse(BaseModel):
    total_checks: int
    total_candidates: int
    pending_ignored_count: int
    confirmed_duplicate_count: int
    linked_followup_count: int
    not_duplicate_count: int
    ignored_rate: float
