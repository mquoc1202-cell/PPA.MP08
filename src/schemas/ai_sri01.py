from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class NormalizeRequestInput(BaseModel):
    """Optional override source text when triggering SRI-01 normalization."""

    source_text: Optional[str] = Field(default=None, max_length=4000)


class NormalizationChangeItem(BaseModel):
    """Single before/after diff segment for side-by-side highlighting."""

    before: str
    after: str
    category: str = "FORMAT"


class NormalizationResultItem(BaseModel):
    """Public DTO for SRI-01 normalization preview and A1 review state."""

    id: int
    request_code: str
    interaction_code: Optional[str] = None
    original_text: str
    normalized_text: str
    changes: List[NormalizationChangeItem] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    review_status: str
    final_text: Optional[str] = None
    review_note: Optional[str] = None
    reviewed_by_username: Optional[str] = None
    reviewed_at_display: Optional[str] = None
    model_name: str
    pipeline_version: str
    used_fallback: bool
    latency_ms: int
    version: int
    created_at_display: str


class NormalizationReviewInput(BaseModel):
    """A1 human review decision payload from SAL."""

    decision: Literal["ACCEPTED", "EDITED", "REJECTED"]
    final_text: Optional[str] = Field(default=None, max_length=4000)
    review_note: Optional[str] = Field(default=None, max_length=500)
    version: int = Field(..., ge=1)


class AIInteractionLogItem(BaseModel):
    """Sanitized AI Foundation audit log item for MGR/ADM."""

    interaction_code: str
    use_case_code: str
    entity_type: str
    entity_code: str
    model_name: str
    pipeline_version: str
    used_fallback: bool
    status: str
    latency_ms: int
    input_summary: str
    error_code: Optional[str] = None
    actor_username: str
    feedback_status: Optional[str] = None
    feedback_note: Optional[str] = None
    reviewed_at_display: Optional[str] = None
    created_at_display: str


class AIInteractionLogListResponse(BaseModel):
    items: List[AIInteractionLogItem]
    total: int
    page: int
    page_size: int
