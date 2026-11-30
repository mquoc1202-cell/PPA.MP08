from typing import List, Optional
from pydantic import BaseModel, Field


class SalTokenActionRequest(BaseModel):
    """
    Request payload for SAL token revocation / re-issuance after manual verification.
    Cites data-model.md LookupTokenAuditLog.reason & LookupTokenAuditLog.verification_method.
    """

    reason: str = Field(..., min_length=3, max_length=500)
    verification_method: Optional[str] = Field(default=None, max_length=200)


class SalTokenAuditItem(BaseModel):
    """
    Audit log item citing data-model.md LookupTokenAuditLog.action,
    LookupTokenAuditLog.actor_username, LookupTokenAuditLog.reason,
    LookupTokenAuditLog.verification_method, and LookupTokenAuditLog.created_at.
    """

    action: str
    actor_username: str
    verification_method: Optional[str] = None
    reason: Optional[str] = None
    created_at_display: str


class SalRequestTokenSummary(BaseModel):
    """
    SAL view of lookup token status and audit logs without exposing raw token or hash.
    Cites data-model.md RequestLookupToken.status, issued_at, revoked_at.
    """

    request_code: str
    service_type: str
    request_status: str
    customer_name: str
    active_token_status: str
    last_issued_at_display: Optional[str] = None
    last_revoked_at_display: Optional[str] = None
    audit_logs: List[SalTokenAuditItem] = Field(default_factory=list)


class SalTokenReissueResponse(BaseModel):
    """One-time plaintext token return payload when SAL reissues a token (NFR-03)."""

    request_code: str
    lookup_token: str
    summary: SalRequestTokenSummary
