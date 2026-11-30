import enum
from datetime import datetime, timezone
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from src.core.database import Base


class RentalAuditAction(str, enum.Enum):
    RESERVE_CREATED = "RESERVE_CREATED"
    RESERVE_UPDATED = "RESERVE_UPDATED"
    RESERVE_RELEASED = "RESERVE_RELEASED"
    HANDED_OVER = "HANDED_OVER"
    RETURNED = "RETURNED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class RentalAuditLog(Base):
    """
    Immutable BR-17 audit trail for RNT-01..RNT-05 RentalRecord lifecycle actions.
    Canonical constraints cited from specs/022-rental-vehicle-reservation/data-model.md:
    - RentalAuditLog.rental_record_id: Integer FK -> rental_records.id (ON DELETE CASCADE), NOT NULL, INDEX
    - RentalAuditLog.action: String(30), NOT NULL, CHECK IN ('RESERVE_CREATED', 'RESERVE_UPDATED',
      'RESERVE_RELEASED', 'HANDED_OVER', 'RETURNED', 'COMPLETED', 'CANCELLED')
    - RentalAuditLog.previous_status: String(20), NULLABLE
    - RentalAuditLog.new_status: String(20), NOT NULL
    - RentalAuditLog.truck_id: Integer FK -> trucks.id (ON DELETE SET NULL), NULLABLE
    - RentalAuditLog.truck_plate: String(20), NULLABLE
    - RentalAuditLog.start_time: DateTime, NULLABLE
    - RentalAuditLog.end_time: DateTime, NULLABLE
    - RentalAuditLog.actor_user_id: Integer FK -> users.id (ON DELETE SET NULL), NULLABLE
    - RentalAuditLog.actor_username: String(50), NOT NULL
    - RentalAuditLog.reason: String(500), NULLABLE
    - RentalAuditLog.customer_communication_note: String(1000), NULLABLE (RNT-02)
    - RentalAuditLog.change_summary: String(1000), NULLABLE
    - RentalAuditLog.created_at: DateTime, NOT NULL, UTC naive, INDEX
    """

    __tablename__ = "rental_audit_logs"
    __table_args__ = (
        CheckConstraint(
            "action IN ('RESERVE_CREATED', 'RESERVE_UPDATED', 'RESERVE_RELEASED', 'HANDED_OVER', 'RETURNED', 'COMPLETED', 'CANCELLED')",
            name="ck_rental_audit_action_valid",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    rental_record_id = Column(
        Integer,
        ForeignKey("rental_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    action = Column(String(30), nullable=False)
    previous_status = Column(String(20), nullable=True)
    new_status = Column(String(20), nullable=False)
    truck_id = Column(Integer, ForeignKey("trucks.id", ondelete="SET NULL"), nullable=True)
    truck_plate = Column(String(20), nullable=True)
    start_time = Column(DateTime, nullable=True)
    end_time = Column(DateTime, nullable=True)
    actor_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_username = Column(String(50), nullable=False)
    reason = Column(String(500), nullable=True)
    customer_communication_note = Column(String(1000), nullable=True)
    change_summary = Column(String(1000), nullable=True)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )

    rental_record = relationship("RentalRecord", back_populates="audit_logs")
