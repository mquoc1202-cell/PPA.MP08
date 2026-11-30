from datetime import datetime
from typing import List, Optional
from sqlalchemy.orm import Session
from src.models.auth_audit_log import AuthAuditLog, AuthEventType
from src.repositories.base import BaseRepository


class AuthAuditRepository(BaseRepository[AuthAuditLog]):
    """Repository persisting secret-free authentication audit records."""

    def __init__(self, db: Session):
        super().__init__(AuthAuditLog, db)

    def record_event(
        self,
        *,
        username_input: str,
        event_type: AuthEventType,
        created_at: datetime,
        user_id: Optional[int] = None,
        client_ip: Optional[str] = None,
        user_agent: Optional[str] = None,
        detail: Optional[str] = None,
    ) -> AuthAuditLog:
        entry = AuthAuditLog(
            username_input=(username_input or "<empty>")[:100],
            user_id=user_id,
            event_type=event_type.value if isinstance(event_type, AuthEventType) else str(event_type),
            client_ip=(client_ip or "")[:64] or None,
            user_agent=(user_agent or "")[:255] or None,
            detail=(detail or "")[:255] or None,
            created_at=created_at,
        )
        self.db.add(entry)
        self.db.commit()
        self.db.refresh(entry)
        return entry

    def list_recent(self, limit: int = 100) -> List[AuthAuditLog]:
        return (
            self.db.query(AuthAuditLog)
            .order_by(AuthAuditLog.created_at.desc(), AuthAuditLog.id.desc())
            .limit(limit)
            .all()
        )
