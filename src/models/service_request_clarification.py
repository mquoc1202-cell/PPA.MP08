import enum
from datetime import datetime, timezone
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from src.core.database import Base


class ClarificationChannel(str, enum.Enum):
    PHONE = "PHONE"
    EMAIL = "EMAIL"
    MEETING = "MEETING"
    OTHER = "OTHER"


class ServiceRequestClarification(Base):
    """
    Immutable supplemental clarification record for SAL-02 (TPL-SAL-002 / BR-17).
    Stored separately so original WEBSITE submission data is NEVER overwritten.
    Canonical constraints cited from data-model.md:
    - ServiceRequestClarification.id: Integer PK, Auto-increment
    - ServiceRequestClarification.service_request_id: Integer FK -> service_requests.id (ON DELETE CASCADE), NOT NULL, INDEX
    - ServiceRequestClarification.contact_channel: String(30), NOT NULL, CHECK IN ('PHONE', 'EMAIL', 'MEETING', 'OTHER')
    - ServiceRequestClarification.summary: String(1000), NOT NULL, length 1..1000
    - ServiceRequestClarification.supplemental_details_json: Text, NULLABLE
    - ServiceRequestClarification.actor_user_id: Integer FK -> users.id (ON DELETE SET NULL), NULLABLE
    - ServiceRequestClarification.actor_username: String(50), NOT NULL
    - ServiceRequestClarification.created_at: DateTime, NOT NULL, UTC, INDEX
    """

    __tablename__ = "service_request_clarifications"
    __table_args__ = (
        CheckConstraint(
            "contact_channel IN ('PHONE', 'EMAIL', 'MEETING', 'OTHER')",
            name="ck_sr_clarification_channel_valid",
        ),
        CheckConstraint(
            "length(summary) >= 1 AND length(summary) <= 1000",
            name="ck_sr_clarification_summary_len",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    service_request_id = Column(
        Integer,
        ForeignKey("service_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    contact_channel = Column(String(30), nullable=False)
    summary = Column(String(1000), nullable=False)
    supplemental_details_json = Column(Text, nullable=True)
    actor_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_username = Column(String(50), nullable=False)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), index=True)

    service_request = relationship("ServiceRequest", back_populates="clarifications")
