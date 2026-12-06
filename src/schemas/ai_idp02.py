from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class IdpValidateInput(BaseModel):
    target_entity_type: Literal["ORDER", "TRIP", "WAREHOUSE_LOT"]
    target_entity_code: str = Field(..., min_length=1, max_length=50)


class IdpValidationFindingItem(BaseModel):
    rule_code: str
    severity: Literal["BLOCKING", "WARNING", "INFO"]
    field_name: str
    extracted_value: Optional[str] = None
    system_value: Optional[str] = None
    message: str


class IdpValidationResponse(BaseModel):
    validation_id: int
    job_id: int
    target_entity_type: str
    target_entity_code: str
    overall_status: str
    blocking_count: int
    warning_count: int
    info_count: int
    findings: List[IdpValidationFindingItem] = Field(default_factory=list)
    validated_by_username: str
    created_at_display: Optional[str] = None


class Idp02MetricsResponse(BaseModel):
    total_validations: int
    passed_count: int
    warning_count: int
    blocked_count: int
    total_blocking_findings: int
    total_warning_findings: int
