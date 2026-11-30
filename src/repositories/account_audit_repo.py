from typing import List, Optional
from sqlalchemy.orm import Session
from src.models.account_audit_log import AccountAuditLog


class AccountAuditRepository:
    """Repository for immutable BR-17 account & role audit logs (ADM-02)."""

    def __init__(self, db: Session):
        self.db = db

    def add_log(
        self,
        *,
        target_user_id: int,
        actor_user_id: Optional[int],
        action: str,
        before_value: Optional[str] = None,
        after_value: Optional[str] = None,
        reason: Optional[str] = None,
    ) -> AccountAuditLog:
        entry = AccountAuditLog(
            target_user_id=target_user_id,
            actor_user_id=actor_user_id,
            action=action,
            before_value=before_value,
            after_value=after_value,
            reason=reason,
        )
        self.db.add(entry)
        return entry

    def list_for_user(self, target_user_id: int, limit: int = 50) -> List[AccountAuditLog]:
        return (
            self.db.query(AccountAuditLog)
            .filter(AccountAuditLog.target_user_id == target_user_id)
            .order_by(AccountAuditLog.created_at.desc(), AccountAuditLog.id.desc())
            .limit(limit)
            .all()
        )
