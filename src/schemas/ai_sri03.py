from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class ClassifyRequestInput(BaseModel):
    source_text: Optional[str] = Field(default=None, max_length=4000)


class ClassificationResultItem(BaseModel):
    id: int
    request_code: str
    interaction_code: Optional[str] = None
    predicted_service_type: str
    predicted_intent: str
    predicted_priority: str
    confidence_score: float
    signals: List[str] = Field(default_factory=list)
    review_status: str
    final_service_type: Optional[str] = None
    final_intent: Optional[str] = None
    final_priority: Optional[str] = None
    review_note: Optional[str] = None
    reviewed_by_username: Optional[str] = None
    reviewed_at_display: Optional[str] = None
    model_name: str
    pipeline_version: str
    used_fallback: bool
    latency_ms: int
    version: int
    created_at_display: str


class ClassificationReviewInput(BaseModel):
    decision: Literal["ACCEPTED", "EDITED", "REJECTED"]
    final_service_type: Optional[
        Literal["FREIGHT", "RENTAL", "WAREHOUSE", "INSUFFICIENT_INFO"]
    ] = None
    final_intent: Optional[
        Literal["INQUIRY", "QUOTE_REQUEST", "CHANGE_REQUEST", "COMPLAINT", "INSUFFICIENT_INFO"]
    ] = None
    final_priority: Optional[Literal["LOW", "NORMAL", "HIGH", "URGENT"]] = None
    review_note: Optional[str] = Field(default=None, max_length=500)
    version: int = Field(..., ge=1)


class ClassificationMetricsResponse(BaseModel):
    total_classifications: int
    accepted_count: int
    edited_count: int
    rejected_count: int
    pending_count: int
    urgent_high_total: int
    urgent_high_false_alarm_count: int
    false_alarm_rate: float
    service_type_distribution: Dict[str, int] = Field(default_factory=dict)
