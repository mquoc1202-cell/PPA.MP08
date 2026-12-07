from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class ExtractRequestInput(BaseModel):
    source_text: Optional[str] = Field(default=None, max_length=4000)
    service_type: Optional[Literal["FREIGHT", "RENTAL", "WAREHOUSE"]] = None


class ExtractedFieldItem(BaseModel):
    field_name: str
    field_label: str
    value: Optional[str] = None
    source_span: Optional[str] = None
    confidence: float = Field(ge=0.0, le=1.0)
    field_status: Literal["EXTRACTED", "CONFIRMED", "CORRECTED"] = "EXTRACTED"
    needs_manual_review: bool = False
    validation_warning: Optional[str] = None


class ExtractionResultItem(BaseModel):
    id: int
    request_code: str
    interaction_code: Optional[str] = None
    service_type: str
    fields: List[ExtractedFieldItem] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    review_status: str
    review_note: Optional[str] = None
    reviewed_by_username: Optional[str] = None
    reviewed_at_display: Optional[str] = None
    model_name: str
    pipeline_version: str
    used_fallback: bool
    latency_ms: int
    version: int
    created_at_display: str


class FieldReviewUpdate(BaseModel):
    field_name: str
    value: Optional[str] = Field(default=None, max_length=1000)
    status: Literal["CONFIRMED", "CORRECTED"] = "CONFIRMED"


class ExtractionReviewInput(BaseModel):
    decision: Literal["CONFIRMED", "CORRECTED", "REJECTED"]
    field_updates: List[FieldReviewUpdate] = Field(default_factory=list)
    review_note: Optional[str] = Field(default=None, max_length=500)
    version: int = Field(..., ge=1)


class ExtractionMetricsResponse(BaseModel):
    total_extractions: int
    total_fields: int
    confirmed_fields: int
    corrected_fields: int
    extracted_pending_fields: int
    low_confidence_fields: int
    confirmation_rate: float
