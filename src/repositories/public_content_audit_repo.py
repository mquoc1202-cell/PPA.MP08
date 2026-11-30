from typing import List, Optional
from sqlalchemy.orm import Session
from src.models.public_content_audit import PublicContentAuditLog
from src.repositories.base import BaseRepository


class PublicContentAuditRepository(BaseRepository[PublicContentAuditLog]):
    """Data access layer for BR-17 immutable CMS content audit trail."""

    def __init__(self, db: Session):
        super().__init__(PublicContentAuditLog, db)

    def create_entry(
        self,
        *,
        public_content_id: int,
        action: str,
        previous_status: Optional[str],
        new_status: str,
        actor_user_id: Optional[int],
        actor_username: str,
        change_summary: Optional[str] = None,
    ) -> PublicContentAuditLog:
        entry = PublicContentAuditLog(
            public_content_id=public_content_id,
            action=action,
            previous_status=previous_status,
            new_status=new_status,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            change_summary=change_summary,
        )
        self.db.add(entry)
        return entry

    def list_by_content_id(self, public_content_id: int) -> List[PublicContentAuditLog]:
        """Return audit logs for a PublicContent page ordered newest first."""
        return (
            self.db.query(PublicContentAuditLog)
            .filter(PublicContentAuditLog.public_content_id == public_content_id)
            .order_by(PublicContentAuditLog.created_at.desc(), PublicContentAuditLog.id.desc())
            .all()
        )
