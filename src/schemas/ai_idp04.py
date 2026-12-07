from typing import List, Optional
from pydantic import BaseModel, Field


class IdpSummarizeInput(BaseModel):
    job_id: Optional[int] = None
    trip_issue_id: Optional[int] = None
    extra_notes: Optional[str] = Field(default=None, max_length=3000)


class IdpSummaryMetricItem(BaseModel):
    label: str
    value: str
    source_ref: str
    source_span: Optional[str] = None


class IdpSummaryResponse(BaseModel):
    summary_id: int
    job_id: Optional[int] = None
    trip_issue_id: Optional[int] = None
    event_summary: str
    parties_involved: List[str] = Field(default_factory=list)
    key_metrics: List[IdpSummaryMetricItem] = Field(default_factory=list)
    discrepancies: List[str] = Field(default_factory=list)
    action_items: List[str] = Field(default_factory=list)
    formatted_text: str
    final_summary_text: Optional[str] = None
    status: str
    created_by_username: str
    saved_by_username: Optional[str] = None
    saved_at_display: Optional[str] = None
    version: int
    provider_source: str = "FALLBACK"
    created_at_display: Optional[str] = None


class IdpSaveNoteInput(BaseModel):
    final_summary_text: str = Field(..., min_length=5, max_length=5000)
    version: int = Field(ge=1)


class Idp04MetricsResponse(BaseModel):
    total_summaries: int
    draft_count: int
    saved_note_count: int
    save_rate: float
