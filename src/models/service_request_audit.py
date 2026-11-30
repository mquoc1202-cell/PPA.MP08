import enum
from datetime import datetime, timezone
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship
from src.core.database import Base


class ServiceRequestAuditAction(str, enum.Enum):
    CREATED_INTERNAL = "CREATED_INTERNAL"
    CUSTOMER_ATTACHED = "CUSTOMER_ATTACHED"
    CLARIFICATION_ADDED = "CLARIFICATION_ADDED"
    STATUS_CHANGED = "STATUS_CHANGED"
    CLOSED_LOST = "CLOSED_LOST"
    TOKEN_REISSUED = "TOKEN_REISSUED"


class ServiceRequestAuditLog(Base):
    """
    Immutable audit trail for SAL-02 ServiceRequest intake & lifecycle (BR-17).
    Canonical constraints cited from data-model.md:
    - ServiceRequestAuditLog.id: Integer PK, Auto-increment
    - ServiceRequestAuditLog.service_request_id: Integer FK -> service_requests.id (ON DELETE CASCADE), NOT NULL, INDEX
    - ServiceRequestAuditLog.action: String(30), NOT NULL, CHECK IN allowed actions
    - ServiceRequestAuditLog.previous_status: String(20), NULLABLE
    - ServiceRequestAuditLog.new_status: String(20), NOT NULL
    - ServiceRequestAuditLog.actor_user_id: Integer FK -> users.id (ON DELETE SET NULL), NULLABLE
    - ServiceRequestAuditLog.actor_username: String(50), NOT NULL, length 1..50
    - ServiceRequestAuditLog.reason: String(500), NULLABLE
    - ServiceRequestAuditLog.change_summary: String(1000), NULLABLE
    - ServiceRequestAuditLog.created_at: DateTime, NOT NULL, UTC, INDEX
    """

    __tablename__ = "service_request_audit_logs"
    __table_args__ = (
        CheckConstraint(
            "action IN ('CREATED_INTERNAL', 'CUSTOMER_ATTACHED', 'CLARIFICATION_ADDED', 'STATUS_CHANGED', 'CLOSED_LOST', 'TOKEN_REISSUED')",
            name="ck_sr_audit_action_valid",
        ),
        CheckConstraint(
            "length(actor_username) >= 1 AND length(actor_username) <= 50",
            name="ck_sr_audit_actor_len",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    service_request_id = Column(
        Integer,
        ForeignKey("service_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    action = Column(String(30), nullable=False)
    previous_status = Column(String(20), nullable=True)
    new_status = Column(String(20), nullable=False)
    actor_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_username = Column(String(50), nullable=False)
    reason = Column(String(500), nullable=True)
    change_summary = Column(String(1000), nullable=True)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), index=True)

    service_request = relationship("ServiceRequest", back_populates="audit_logs")
