from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import relationship

from src.core.database import Base


class PaymentDueDateAuditLog(Base):
    """
    Immutable BR-17 audit trail for ServiceOrder.payment_due_date updates (PAY-04).
    Preserves historical overdue status (was_overdue_before) across extensions.
    Canonical constraints cited from specs/036-payment-debt-history-lookup/data-model.md (§1.1):
    - PaymentDueDateAuditLog.service_order_id: Integer FK -> service_orders.id (ON DELETE CASCADE), NOT NULL, INDEX
    - PaymentDueDateAuditLog.previous_due_date: Date, NOT NULL
    - PaymentDueDateAuditLog.new_due_date: Date, NOT NULL
    - PaymentDueDateAuditLog.was_overdue_before: Boolean, NOT NULL, DEFAULT False
    - PaymentDueDateAuditLog.remaining_amount_snapshot_vnd: Integer, NOT NULL, CHECK (>= 0)
    - PaymentDueDateAuditLog.reason: String(500), NOT NULL, CHECK length(trim(reason)) >= 3
    - PaymentDueDateAuditLog.updated_by_user_id: Integer FK -> users.id (ON DELETE SET NULL), NULLABLE
    - PaymentDueDateAuditLog.updated_by_username: String(50), NOT NULL
    - PaymentDueDateAuditLog.updated_by_role: String(20), NOT NULL
    - PaymentDueDateAuditLog.idempotency_key: String(80), NULLABLE, INDEX
    - PaymentDueDateAuditLog.created_at: DateTime, NOT NULL, UTC naive, INDEX
    """

    __tablename__ = "payment_due_date_logs"
    __table_args__ = (
        CheckConstraint(
            "remaining_amount_snapshot_vnd >= 0",
            name="ck_pay_due_log_rem_nonneg",
        ),
        CheckConstraint(
            "length(trim(reason)) >= 3",
            name="ck_pay_due_log_reason_len",
        ),
        Index("ix_pay_due_log_order_idem", "service_order_id", "idempotency_key"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    service_order_id = Column(
        Integer,
        ForeignKey("service_orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    previous_due_date = Column(Date, nullable=False)
    new_due_date = Column(Date, nullable=False)
    was_overdue_before = Column(Boolean, nullable=False, default=False)
    remaining_amount_snapshot_vnd = Column(Integer, nullable=False)
    reason = Column(String(500), nullable=False)
    updated_by_user_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_by_username = Column(String(50), nullable=False)
    updated_by_role = Column(String(20), nullable=False)
    idempotency_key = Column(String(80), nullable=True, index=True)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )

    service_order = relationship("ServiceOrder", back_populates="due_date_logs")
