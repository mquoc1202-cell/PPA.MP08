import enum
from datetime import datetime, timezone
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship
from src.core.database import Base


class CustomerAuditAction(str, enum.Enum):
    CREATED = "CREATED"
    CREATED_SEPARATE_OVERRIDE = "CREATED_SEPARATE_OVERRIDE"
    UPDATED = "UPDATED"
    UPDATED_SEPARATE_OVERRIDE = "UPDATED_SEPARATE_OVERRIDE"
    DEACTIVATED = "DEACTIVATED"
    REACTIVATED = "REACTIVATED"


class CustomerAuditLog(Base):
    """
    Immutable audit log for SAL-01 customer profile lifecycle changes (BR-17).
    Canonical constraints cited from data-model.md:
    - CustomerAuditLog.id: Integer PK, Auto-increment
    - CustomerAuditLog.customer_id: Integer FK -> customers.id (ON DELETE CASCADE), NOT NULL, INDEX
    - CustomerAuditLog.action: String(30), NOT NULL, CHECK IN allowed CustomerAuditAction values
    - CustomerAuditLog.previous_status: String(20), NULLABLE, CHECK IN ('ACTIVE', 'INACTIVE')
    - CustomerAuditLog.new_status: String(20), NOT NULL, CHECK IN ('ACTIVE', 'INACTIVE')
    - CustomerAuditLog.actor_user_id: Integer FK -> users.id (ON DELETE SET NULL), NULLABLE
    - CustomerAuditLog.actor_username: String(50), NOT NULL, length 1..50
    - CustomerAuditLog.reason: String(500), NULLABLE
    - CustomerAuditLog.change_summary: String(1000), NULLABLE
    - CustomerAuditLog.created_at: DateTime, NOT NULL, UTC, INDEX
    """

    __tablename__ = "customer_audit_logs"
    __table_args__ = (
        CheckConstraint(
            "action IN ('CREATED', 'CREATED_SEPARATE_OVERRIDE', 'UPDATED', 'UPDATED_SEPARATE_OVERRIDE', 'DEACTIVATED', 'REACTIVATED')",
            name="ck_customer_audit_action_valid",
        ),
        CheckConstraint(
            "previous_status IS NULL OR previous_status IN ('ACTIVE', 'INACTIVE')",
            name="ck_customer_audit_prev_status_valid",
        ),
        CheckConstraint(
            "new_status IN ('ACTIVE', 'INACTIVE')",
            name="ck_customer_audit_new_status_valid",
        ),
        CheckConstraint(
            "length(actor_username) >= 1 AND length(actor_username) <= 50",
            name="ck_customer_audit_actor_len",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    customer_id = Column(
        Integer,
        ForeignKey("customers.id", ondelete="CASCADE"),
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

    customer = relationship("Customer", back_populates="audit_logs")
