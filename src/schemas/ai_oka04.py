from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class ContextNextStepRequest(BaseModel):
    entity_type: Literal["ORDER", "TRIP", "WAREHOUSE_LOT", "RECEIVABLE"]
    entity_code: str = Field(..., min_length=1, max_length=60)
    expected_status: Optional[str] = Field(default=None, max_length=40)
    expected_version: Optional[int] = Field(default=None, ge=1)
    question: str = Field(default="Bước tiếp theo hợp lệ là gì?", max_length=500)


class ChecklistStepItem(BaseModel):
    step_title: str
    target_status: Optional[str] = None
    is_allowed_by_srs: bool = True
    can_execute: bool = False
    action_url: Optional[str] = None
    required_roles: List[str] = Field(default_factory=list)


class ContextNextStepResponse(BaseModel):
    entity_type: str
    entity_code: str
    current_status: str
    current_version: Optional[int] = None
    stale_context: bool = False
    reload_message: Optional[str] = None
    hard_rules: List[str] = Field(default_factory=list)
    operational_guidance: List[str] = Field(default_factory=list)
    checklist: List[ChecklistStepItem] = Field(default_factory=list)
    citations: List[str] = Field(default_factory=list)
    provider_source: str = "FALLBACK"
