import enum
from datetime import datetime, timezone
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from src.core.database import Base


class CommunicationEntryType(str, enum.Enum):
    COMMUNICATION = "COMMUNICATION"
    AMENDMENT = "AMENDMENT"


class ServiceRequestCommunicationLog(Base):
    """
    Append-only communication log and amendment record for SAL-03 (TPL-SAL-002 / BR-16 / BR-17).
    Stored entries are strictly immutable; corrections append AMENDMENT rows referencing parent_log_id.
    Canonical constraints cited from data-model.md:
    - ServiceRequestCommunicationLog.service_request_id: Integer FK -> service_requests.id (ON DELETE CASCADE), NOT NULL, INDEX
    - ServiceRequestCommunicationLog.entry_type: String(20), NOT NULL, CHECK IN ('COMMUNICATION', 'AMENDMENT')
    - ServiceRequestCommunicationLog.parent_log_id: Integer FK -> service_request_communications.id (ON DELETE SET NULL), NULLABLE, INDEX
    - ServiceRequestCommunicationLog.contact_channel: String(20), NOT NULL, CHECK IN ('PHONE', 'EMAIL', 'MEETING', 'OTHER')
    - ServiceRequestCommunicationLog.content: String(2000), NOT NULL, length 3..2000
    - ServiceRequestCommunicationLog.actual_contact_at: DateTime, NOT NULL, UTC naive, INDEX
    - ServiceRequestCommunicationLog.next_action: String(500), NULLABLE
    - ServiceRequestCommunicationLog.next_follow_up_at: DateTime, NULLABLE
    - ServiceRequestCommunicationLog.amendment_reason: String(500), NULLABLE
    - ServiceRequestCommunicationLog.actor_user_id: Integer FK -> users.id (ON DELETE SET NULL), NULLABLE
    - ServiceRequestCommunicationLog.actor_username: String(50), NOT NULL, length 1..50
    - ServiceRequestCommunicationLog.created_at: DateTime, NOT NULL, UTC naive, INDEX
    """

    __tablename__ = "service_request_communications"
    __table_args__ = (
        CheckConstraint(
            "entry_type IN ('COMMUNICATION', 'AMENDMENT')",
            name="ck_sr_comm_entry_type_valid",
        ),
        CheckConstraint(
            "contact_channel IN ('PHONE', 'EMAIL', 'MEETING', 'OTHER')",
            name="ck_sr_comm_channel_valid",
        ),
        CheckConstraint(
            "length(content) >= 3 AND length(content) <= 2000",
            name="ck_sr_comm_content_len",
        ),
        CheckConstraint(
            "length(actor_username) >= 1 AND length(actor_username) <= 50",
            name="ck_sr_comm_actor_len",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    service_request_id = Column(
        Integer,
        ForeignKey("service_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    entry_type = Column(String(20), nullable=False, default=CommunicationEntryType.COMMUNICATION.value)
    parent_log_id = Column(
        Integer,
        ForeignKey("service_request_communications.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    contact_channel = Column(String(20), nullable=False)
    content = Column(String(2000), nullable=False)
    actual_contact_at = Column(DateTime, nullable=False, index=True)
    next_action = Column(String(500), nullable=True)
    next_follow_up_at = Column(DateTime, nullable=True)
    amendment_reason = Column(String(500), nullable=True)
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

    service_request = relationship("ServiceRequest", back_populates="communication_logs")
    parent_log = relationship("ServiceRequestCommunicationLog", remote_side=[id])
