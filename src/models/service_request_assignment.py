import enum
from datetime import datetime, timezone
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from src.core.database import Base


class AssignmentAuditAction(str, enum.Enum):
    ASSIGNED = "ASSIGNED"
    REASSIGNED = "REASSIGNED"


class ServiceRequestAssignmentLog(Base):
    """
    Immutable audit log for SAL-03 ServiceRequest assignee changes (BR-17).
    Canonical constraints cited from data-model.md:
    - ServiceRequestAssignmentLog.service_request_id: Integer FK -> service_requests.id (ON DELETE CASCADE), NOT NULL, INDEX
    - ServiceRequestAssignmentLog.action: String(20), NOT NULL, CHECK IN ('ASSIGNED', 'REASSIGNED')
    - ServiceRequestAssignmentLog.previous_assignee_user_id: Integer FK -> users.id (ON DELETE SET NULL), NULLABLE
    - ServiceRequestAssignmentLog.previous_assignee_username: String(50), NULLABLE
    - ServiceRequestAssignmentLog.new_assignee_user_id: Integer FK -> users.id (ON DELETE SET NULL), NULLABLE
    - ServiceRequestAssignmentLog.new_assignee_username: String(50), NOT NULL, length 1..50
    - ServiceRequestAssignmentLog.reason: String(500), NULLABLE
    - ServiceRequestAssignmentLog.actor_user_id: Integer FK -> users.id (ON DELETE SET NULL), NULLABLE
    - ServiceRequestAssignmentLog.actor_username: String(50), NOT NULL, length 1..50
    - ServiceRequestAssignmentLog.created_at: DateTime, NOT NULL, UTC naive, INDEX
    """

    __tablename__ = "service_request_assignment_logs"
    __table_args__ = (
        CheckConstraint(
            "action IN ('ASSIGNED', 'REASSIGNED')",
            name="ck_sr_assignment_action_valid",
        ),
        CheckConstraint(
            "length(new_assignee_username) >= 1 AND length(new_assignee_username) <= 50",
            name="ck_sr_assignment_new_user_len",
        ),
        CheckConstraint(
            "length(actor_username) >= 1 AND length(actor_username) <= 50",
            name="ck_sr_assignment_actor_len",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    service_request_id = Column(
        Integer,
        ForeignKey("service_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    action = Column(String(20), nullable=False)
    previous_assignee_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    previous_assignee_username = Column(String(50), nullable=True)
    new_assignee_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    new_assignee_username = Column(String(50), nullable=False)
    reason = Column(String(500), nullable=True)
    actor_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_username = Column(String(50), nullable=False)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )

    service_request = relationship("ServiceRequest", back_populates="assignment_logs")
