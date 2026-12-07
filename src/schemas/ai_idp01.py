from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class IdpExtractedFieldItem(BaseModel):
    field_name: str
    field_label: str
    value: Optional[str] = None
    source_span: Optional[str] = None
    confidence: float = Field(ge=0.0, le=1.0)
    needs_manual_review: bool = False
    warning: Optional[str] = None


class IdpFieldEditHistoryItem(BaseModel):
    field_name: str
    old_value: Optional[str] = None
    new_value: Optional[str] = None
    edited_by_username: str
    edited_at_display: Optional[str] = None


class IdpJobResponse(BaseModel):
    job_id: int
    job_code: str
    original_filename: str
    mime_type: str
    file_size_bytes: int
    status: str
    retry_count: int
    doc_type: str
    classification_confidence: float
    extracted_fields: List[IdpExtractedFieldItem] = Field(default_factory=list)
    reviewed_fields: Optional[List[IdpExtractedFieldItem]] = None
    warnings: List[str] = Field(default_factory=list)
    needs_manual_review: bool = False
    error_message: Optional[str] = None
    edit_history: List[IdpFieldEditHistoryItem] = Field(default_factory=list)
    uploaded_by_username: str
    reviewed_by_username: Optional[str] = None
    reviewed_at_display: Optional[str] = None
    version: int
    provider_source: str = "FALLBACK"
    created_at_display: Optional[str] = None


class IdpFieldReviewUpdate(BaseModel):
    field_name: str
    value: Optional[str] = Field(default=None, max_length=500)


class IdpReviewInput(BaseModel):
    decision: Literal["CONFIRMED", "CORRECTED", "REJECTED"]
    field_updates: List[IdpFieldReviewUpdate] = Field(default_factory=list)
    review_note: Optional[str] = Field(default=None, max_length=500)
    version: int = Field(ge=1)


class IdpMetricsResponse(BaseModel):
    total_jobs: int
    extracted_count: int
    confirmed_count: int
    corrected_count: int
    rejected_count: int
    failed_count: int
    manual_review_count: int
    confirmation_rate: float
