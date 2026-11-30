from datetime import datetime, timezone
from typing import List, Optional
from sqlalchemy.orm import Session

from src.models.lookup_token import (
    LookupTokenAction,
    LookupTokenAuditLog,
    LookupTokenStatus,
    RequestLookupToken,
)
from src.repositories.base import BaseRepository


class LookupTokenRepository(BaseRepository[RequestLookupToken]):
    """Data access layer for hashed lookup tokens and immutable token audit logs (NFR-03 / BR-17)."""

    def __init__(self, db: Session):
        super().__init__(RequestLookupToken, db)

    def get_active_by_request_id(self, service_request_id: int) -> Optional[RequestLookupToken]:
        """Return currently ACTIVE lookup token record for a ServiceRequest, if any."""
        return (
            self.db.query(RequestLookupToken)
            .filter(
                RequestLookupToken.service_request_id == service_request_id,
                RequestLookupToken.status == LookupTokenStatus.ACTIVE.value,
            )
            .order_by(RequestLookupToken.id.desc())
            .first()
        )

    def get_latest_by_request_id(self, service_request_id: int) -> Optional[RequestLookupToken]:
        """Return most recent lookup token record regardless of status."""
        return (
            self.db.query(RequestLookupToken)
            .filter(RequestLookupToken.service_request_id == service_request_id)
            .order_by(RequestLookupToken.id.desc())
            .first()
        )

    def list_audit_logs_by_request_id(self, service_request_id: int) -> List[LookupTokenAuditLog]:
        """Return chronological token audit logs for a ServiceRequest (newest first)."""
        return (
            self.db.query(LookupTokenAuditLog)
            .filter(LookupTokenAuditLog.service_request_id == service_request_id)
            .order_by(LookupTokenAuditLog.created_at.desc(), LookupTokenAuditLog.id.desc())
            .all()
        )

    def issue_token_atomic(
        self,
        service_request_id: int,
        token_hash: str,
        actor_user_id: Optional[int],
        actor_username: str,
        action: LookupTokenAction,
        reason: Optional[str] = None,
        verification_method: Optional[str] = None,
    ) -> RequestLookupToken:
        """
        Atomically revoke any existing ACTIVE token(s) for this ServiceRequest,
        persist the new hashed ACTIVE token, and record an audit log entry.
        """
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        active_tokens = (
            self.db.query(RequestLookupToken)
            .filter(
                RequestLookupToken.service_request_id == service_request_id,
                RequestLookupToken.status == LookupTokenStatus.ACTIVE.value,
            )
            .all()
        )
        for old_tok in active_tokens:
            old_tok.status = LookupTokenStatus.REVOKED.value
            old_tok.revoked_at = now_utc

        new_token = RequestLookupToken(
            service_request_id=service_request_id,
            token_hash=token_hash,
            status=LookupTokenStatus.ACTIVE.value,
            issued_at=now_utc,
            revoked_at=None,
            issued_by_user_id=actor_user_id,
        )
        audit_row = LookupTokenAuditLog(
            service_request_id=service_request_id,
            action=action.value,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            verification_method=verification_method,
            reason=reason,
            created_at=now_utc,
        )
        self.db.add(new_token)
        self.db.add(audit_row)
        self.db.commit()
        self.db.refresh(new_token)
        return new_token

    def revoke_active_tokens_atomic(
        self,
        service_request_id: int,
        actor_user_id: int,
        actor_username: str,
        reason: str,
    ) -> int:
        """
        Atomically revoke all ACTIVE tokens for a ServiceRequest and log REVOKED audit event.
        Returns count of revoked tokens.
        """
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        active_tokens = (
            self.db.query(RequestLookupToken)
            .filter(
                RequestLookupToken.service_request_id == service_request_id,
                RequestLookupToken.status == LookupTokenStatus.ACTIVE.value,
            )
            .all()
        )
        if not active_tokens:
            return 0

        for tok in active_tokens:
            tok.status = LookupTokenStatus.REVOKED.value
            tok.revoked_at = now_utc

        audit_row = LookupTokenAuditLog(
            service_request_id=service_request_id,
            action=LookupTokenAction.REVOKED.value,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            reason=reason,
            created_at=now_utc,
        )
        self.db.add(audit_row)
        self.db.commit()
        return len(active_tokens)
