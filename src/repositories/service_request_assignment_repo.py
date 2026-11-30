from datetime import datetime
from typing import Optional
from sqlalchemy.orm import Session

from src.models.service_request_assignment import ServiceRequestAssignmentLog
from src.models.service_request_communication import ServiceRequestCommunicationLog


class ServiceRequestAssignmentRepository:
    """Append-only repository for SAL-03 assignee audits and communication logs."""

    def __init__(self, db: Session):
        self.db = db

    def add_assignment_log(
        self,
        *,
        service_request_id: int,
        action: str,
        previous_assignee_user_id: Optional[int],
        previous_assignee_username: Optional[str],
        new_assignee_user_id: Optional[int],
        new_assignee_username: str,
        reason: Optional[str],
        actor_user_id: Optional[int],
        actor_username: str,
    ) -> ServiceRequestAssignmentLog:
        row = ServiceRequestAssignmentLog(
            service_request_id=service_request_id,
            action=action,
            previous_assignee_user_id=previous_assignee_user_id,
            previous_assignee_username=previous_assignee_username,
            new_assignee_user_id=new_assignee_user_id,
            new_assignee_username=new_assignee_username,
            reason=reason,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
        )
        self.db.add(row)
        return row

    def add_communication_log(
        self,
        *,
        service_request_id: int,
        entry_type: str,
        parent_log_id: Optional[int],
        contact_channel: str,
        content: str,
        actual_contact_at: datetime,
        next_action: Optional[str],
        next_follow_up_at: Optional[datetime],
        amendment_reason: Optional[str],
        actor_user_id: Optional[int],
        actor_username: str,
    ) -> ServiceRequestCommunicationLog:
        row = ServiceRequestCommunicationLog(
            service_request_id=service_request_id,
            entry_type=entry_type,
            parent_log_id=parent_log_id,
            contact_channel=contact_channel,
            content=content,
            actual_contact_at=actual_contact_at,
            next_action=next_action,
            next_follow_up_at=next_follow_up_at,
            amendment_reason=amendment_reason,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
        )
        self.db.add(row)
        return row

    def get_communication_log_by_id(self, log_id: int) -> Optional[ServiceRequestCommunicationLog]:
        return (
            self.db.query(ServiceRequestCommunicationLog)
            .filter(ServiceRequestCommunicationLog.id == log_id)
            .first()
        )
