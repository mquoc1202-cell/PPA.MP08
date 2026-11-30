import enum
from datetime import datetime, timezone
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from src.core.database import Base


class QuoteAuditAction(str, enum.Enum):
    DRAFT_CREATED = "DRAFT_CREATED"
    DRAFT_UPDATED = "DRAFT_UPDATED"
    ISSUED = "ISSUED"
    SUPERSEDED = "SUPERSEDED"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"


class QuoteAuditLog(Base):
    """
    Immutable audit log for SAL-04 Quote lifecycle & price history (BR-17).
    Canonical constraints cited from data-model.md:
    - QuoteAuditLog.quote_id: Integer FK -> quotes.id (ON DELETE CASCADE), NOT NULL, INDEX
    - QuoteAuditLog.action: String(30), NOT NULL, CHECK IN ('DRAFT_CREATED', 'DRAFT_UPDATED', 'ISSUED', 'SUPERSEDED', 'ACCEPTED', 'REJECTED')
    - QuoteAuditLog.previous_status: String(20), NULLABLE
    - QuoteAuditLog.new_status: String(20), NOT NULL
    - QuoteAuditLog.total_amount_vnd: Integer, NOT NULL
    - QuoteAuditLog.actor_user_id: Integer FK -> users.id (ON DELETE SET NULL), NULLABLE
    - QuoteAuditLog.actor_username: String(50), NOT NULL, length 1..50
    - QuoteAuditLog.change_summary: String(1000), NULLABLE
    - QuoteAuditLog.created_at: DateTime, NOT NULL, UTC naive, INDEX
    """

    __tablename__ = "quote_audit_logs"
    __table_args__ = (
        CheckConstraint(
            "action IN ('DRAFT_CREATED', 'DRAFT_UPDATED', 'ISSUED', 'SUPERSEDED', 'ACCEPTED', 'REJECTED')",
            name="ck_quote_audit_action_valid",
        ),
        CheckConstraint(
            "length(actor_username) >= 1 AND length(actor_username) <= 50",
            name="ck_quote_audit_actor_len",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    quote_id = Column(
        Integer,
        ForeignKey("quotes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    action = Column(String(30), nullable=False)
    previous_status = Column(String(20), nullable=True)
    new_status = Column(String(20), nullable=False)
    total_amount_vnd = Column(Integer, nullable=False)
    actor_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_username = Column(String(50), nullable=False)
    change_summary = Column(String(1000), nullable=True)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )

    quote = relationship("Quote", back_populates="audit_logs")
