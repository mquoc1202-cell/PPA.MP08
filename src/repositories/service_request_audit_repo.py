from typing import Optional
from sqlalchemy.orm import Session

from src.models.service_request_audit import ServiceRequestAuditLog
from src.models.service_request_clarification import ServiceRequestClarification


class ServiceRequestAuditRepository:
    """Data access layer for immutable SAL-02 clarifications and audit entries (TPL-SAL-002 / BR-17)."""

    def __init__(self, db: Session):
        self.db = db

    def add_clarification(
        self,
        *,
        service_request_id: int,
        contact_channel: str,
        summary: str,
        supplemental_details_json: Optional[str],
        actor_user_id: Optional[int],
        actor_username: str,
    ) -> ServiceRequestClarification:
        row = ServiceRequestClarification(
            service_request_id=service_request_id,
            contact_channel=contact_channel,
            summary=summary,
            supplemental_details_json=supplemental_details_json,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
        )
        self.db.add(row)
        return row

    def add_audit_log(
        self,
        *,
        service_request_id: int,
        action: str,
        previous_status: Optional[str],
        new_status: str,
        actor_user_id: Optional[int],
        actor_username: str,
        reason: Optional[str] = None,
        change_summary: Optional[str] = None,
    ) -> ServiceRequestAuditLog:
        row = ServiceRequestAuditLog(
            service_request_id=service_request_id,
            action=action,
            previous_status=previous_status,
            new_status=new_status,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            reason=reason,
            change_summary=change_summary,
        )
        self.db.add(row)
        return row
