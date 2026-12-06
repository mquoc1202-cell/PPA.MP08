from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class GenerateClarificationInput(BaseModel):
    override_notes: Optional[str] = Field(default=None, max_length=3000)


class ClarificationQuestionItem(BaseModel):
    field_name: str
    question: str
    reason: str


class HandoverSummaryItem(BaseModel):
    need_summary: str
    confirmed_data: List[str] = Field(default_factory=list)
    unclear_items: List[str] = Field(default_factory=list)
    deadline: Optional[str] = None
    reference_code: str
    formatted_text: str


class ClarificationDraftResponse(BaseModel):
    draft_id: int
    request_code: str
    service_type: str
    missing_fields: List[str] = Field(default_factory=list)
    conflict_items: List[str] = Field(default_factory=list)
    questions: List[ClarificationQuestionItem] = Field(default_factory=list)
    handover_summary: HandoverSummaryItem
    final_questions: Optional[List[str]] = None
    final_handover_summary: Optional[str] = None
    review_status: str
    usefulness_rating: Optional[int] = None
    review_note: Optional[str] = None
    reviewed_by_username: Optional[str] = None
    reviewed_at_display: Optional[str] = None
    version: int
    provider_source: str = "FALLBACK"
    ai_interaction_id: Optional[int] = None
    created_at_display: Optional[str] = None


class ClarificationReviewInput(BaseModel):
    action: Literal["ACCEPTED", "EDITED", "REJECTED"]
    final_questions: Optional[List[str]] = None
    final_handover_summary: Optional[str] = Field(default=None, max_length=4000)
    usefulness_rating: Optional[int] = Field(default=None, ge=1, le=5)
    review_note: Optional[str] = Field(default=None, max_length=500)
    version: int = Field(ge=1)


class ClarificationMetricsResponse(BaseModel):
    total_drafts: int
    accepted_count: int
    edited_count: int
    rejected_count: int
    draft_pending_count: int
    acceptance_rate: float
    avg_usefulness_rating: Optional[float] = None
    rated_count: int
