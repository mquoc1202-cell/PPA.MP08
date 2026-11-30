from typing import List, Optional
from sqlalchemy.orm import Session
from src.models.customer_audit import CustomerAuditLog
from src.repositories.base import BaseRepository


class CustomerAuditRepository(BaseRepository[CustomerAuditLog]):
    """Data access layer for BR-17 immutable Customer audit logs."""

    def __init__(self, db: Session):
        super().__init__(CustomerAuditLog, db)

    def create_entry(
        self,
        *,
        customer_id: int,
        action: str,
        previous_status: Optional[str],
        new_status: str,
        actor_user_id: Optional[int],
        actor_username: str,
        reason: Optional[str] = None,
        change_summary: Optional[str] = None,
    ) -> CustomerAuditLog:
        entry = CustomerAuditLog(
            customer_id=customer_id,
            action=action,
            previous_status=previous_status,
            new_status=new_status,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            reason=reason,
            change_summary=change_summary,
        )
        self.db.add(entry)
        return entry

    def list_by_customer_id(self, customer_id: int) -> List[CustomerAuditLog]:
        return (
            self.db.query(CustomerAuditLog)
            .filter(CustomerAuditLog.customer_id == customer_id)
            .order_by(CustomerAuditLog.created_at.desc(), CustomerAuditLog.id.desc())
            .all()
        )
