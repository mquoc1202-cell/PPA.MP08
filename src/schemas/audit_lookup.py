from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

VALID_AUDIT_ENTITY_TYPES = (
    "REQUEST",
    "QUOTE",
    "ORDER",
    "TRIP",
    "RENTAL",
    "WAREHOUSE_LOT",
    "PAYMENT",
    "ACCOUNT",
    "CATALOG",
    "CMS",
)


class UnifiedAuditEntry(BaseModel):
    audit_category: str = "BUSINESS_AUDIT"
    source_table: str
    entity_type: str
    entity_code: str
    action: str
    actor_username: Optional[str] = None
    before_value: Optional[str] = None
    after_value: Optional[str] = None
    reason: Optional[str] = None
    source_url: Optional[str] = None
    created_at_utc: datetime
    created_at_vn: str


class AuditLookupResponse(BaseModel):
    success: bool = True
    data: List[UnifiedAuditEntry] = Field(default_factory=list)
    error: Optional[str] = None
    meta: Dict[str, Any] = Field(default_factory=dict)
