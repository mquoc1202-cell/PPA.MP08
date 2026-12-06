from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class TemplateFieldItem(BaseModel):
    field_name: str
    field_label: str
    category: Literal["SYSTEM", "USER_INPUT", "APPROVAL_REQUIRED"]
    source_hint: str
    required: bool = True
    value: Optional[str] = None  # Always None when missing (never fabricated)


class TemplateRecommendInput(BaseModel):
    situation: str = Field(..., min_length=3, max_length=1000)
    top_k: int = Field(default=3, ge=1, le=3)


class TemplateRecommendationItem(BaseModel):
    doc_id: int
    doc_code: str
    template_code: str
    title: str
    doc_type: str
    version: str
    status: str
    subsystem: str
    situation_summary: str
    guidance_steps: List[str] = Field(default_factory=list)
    system_fields: List[TemplateFieldItem] = Field(default_factory=list)
    user_input_fields: List[TemplateFieldItem] = Field(default_factory=list)
    approval_required_fields: List[TemplateFieldItem] = Field(default_factory=list)
    score: float = 0.0


class TemplateRecommendResponse(BaseModel):
    situation: str
    recommendations: List[TemplateRecommendationItem] = Field(default_factory=list)
    message: Optional[str] = None
    provider_source: str = "FALLBACK"


class ActiveReplacementRef(BaseModel):
    doc_id: int
    doc_code: str
    version: str
    title: str


class TemplateDetailResponse(BaseModel):
    doc_id: int
    doc_code: str
    template_code: str
    title: str
    doc_type: str
    version: str
    status: str
    effective_date: Optional[str] = None
    subsystem: str
    situation_summary: str
    guidance_steps: List[str] = Field(default_factory=list)
    system_fields: List[TemplateFieldItem] = Field(default_factory=list)
    user_input_fields: List[TemplateFieldItem] = Field(default_factory=list)
    approval_required_fields: List[TemplateFieldItem] = Field(default_factory=list)
    is_superseded: bool = False
    superseded_warning: Optional[str] = None
    active_replacement: Optional[ActiveReplacementRef] = None
