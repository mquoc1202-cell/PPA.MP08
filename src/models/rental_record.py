import enum
from datetime import datetime, timezone
from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from src.core.database import Base


class RentalStatus(str, enum.Enum):
    UNASSIGNED = "UNASSIGNED"
    RESERVED = "RESERVED"
    HANDED_OVER = "HANDED_OVER"
    RETURNED = "RETURNED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class RentalRecord(Base):
    """
    SQLAlchemy Model for initial RENTAL operational record (SRS 4.2 & 5).
    Canonical constraints cited from data-model.md:
    - RentalRecord.rental_code: String(30), UNIQUE, NOT NULL (RNT-YYYYMMDD-XXXXXX)
    - RentalRecord.customer_id: Integer FK -> customers.id (ON DELETE RESTRICT), NOT NULL
    - RentalRecord.status: String(20), NOT NULL, DEFAULT 'UNASSIGNED',
      CHECK IN ('UNASSIGNED', 'RESERVED', 'HANDED_OVER', 'RETURNED', 'COMPLETED', 'CANCELLED')
    - RentalRecord.desired_vehicle_type: String(150), NOT NULL
    - RentalRecord.expected_start_time / expected_end_time: DateTime, NOT NULL
    - RentalRecord.rental_purpose: String(500), NOT NULL
    - RentalRecord.recipient_name: String(200), NOT NULL
    - RentalRecord.recipient_phone: String(20), NOT NULL
    - RentalRecord.assigned_truck_id: Integer FK -> trucks.id, NULLABLE
    - RentalRecord.created_at / updated_at: DateTime, NOT NULL
    """

    __tablename__ = "rental_records"
    __table_args__ = (
        CheckConstraint(
            "status IN ('UNASSIGNED', 'RESERVED', 'HANDED_OVER', 'RETURNED', 'COMPLETED', 'CANCELLED')",
            name="ck_rental_record_status_valid",
        ),
        CheckConstraint(
            "handover_odometer_km IS NULL OR handover_odometer_km >= 0",
            name="ck_rental_handover_odometer_non_negative",
        ),
        CheckConstraint(
            "return_odometer_km IS NULL OR return_odometer_km >= 0",
            name="ck_rental_return_odometer_non_negative",
        ),
        CheckConstraint(
            "late_minutes >= 0",
            name="ck_rental_late_minutes_non_negative",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    rental_code = Column(String(30), nullable=False, unique=True, index=True)
    customer_id = Column(
        Integer,
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status = Column(String(20), nullable=False, default=RentalStatus.UNASSIGNED.value, index=True)
    desired_vehicle_type = Column(String(150), nullable=False)
    expected_start_time = Column(DateTime, nullable=False)
    expected_end_time = Column(DateTime, nullable=False)
    rental_purpose = Column(String(500), nullable=False)
    recipient_name = Column(String(200), nullable=False)
    recipient_phone = Column(String(20), nullable=False)
    assigned_truck_id = Column(
        Integer,
        ForeignKey("trucks.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    reserved_start_time = Column(DateTime, nullable=True)
    reserved_end_time = Column(DateTime, nullable=True)
    reserved_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reserved_by_username = Column(String(50), nullable=True)
    reserved_at = Column(DateTime, nullable=True)
    actual_handover_at = Column(DateTime, nullable=True)
    handover_recorded_at = Column(DateTime, nullable=True)
    handover_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    handover_by_username = Column(String(50), nullable=True)
    handover_receiver_name = Column(String(200), nullable=True)
    handover_receiver_phone = Column(String(30), nullable=True)
    handover_odometer_km = Column(Integer, nullable=True)
    handover_body_condition = Column(String(2000), nullable=True)
    handover_fuel_level = Column(String(500), nullable=True)
    handover_accessories = Column(String(2000), nullable=True)
    handover_idempotency_key = Column(String(80), nullable=True, index=True)
    identity_verification_required = Column(Boolean, nullable=False, default=False)
    identity_verification_note = Column(String(500), nullable=True)
    identity_doc_retention_until = Column(DateTime, nullable=True)
    actual_return_at = Column(DateTime, nullable=True)
    return_recorded_at = Column(DateTime, nullable=True)
    return_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    return_by_username = Column(String(50), nullable=True)
    return_person_name = Column(String(200), nullable=True)
    return_person_phone = Column(String(30), nullable=True)
    return_odometer_km = Column(Integer, nullable=True)
    return_body_condition = Column(String(2000), nullable=True)
    return_fuel_level = Column(String(500), nullable=True)
    return_accessories = Column(String(2000), nullable=True)
    return_needs_maintenance = Column(Boolean, nullable=False, default=False)
    return_maintenance_note = Column(String(500), nullable=True)
    late_minutes = Column(Integer, nullable=False, default=0)
    return_idempotency_key = Column(String(80), nullable=True, index=True)
    completed_at = Column(DateTime, nullable=True)
    completed_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    completed_by_username = Column(String(50), nullable=True)
    completion_note = Column(String(1000), nullable=True)
    completion_idempotency_key = Column(String(80), nullable=True, index=True)
    version = Column(Integer, nullable=False, default=1)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )
    updated_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    customer = relationship("Customer", foreign_keys=[customer_id])
    assigned_truck = relationship("Truck", foreign_keys=[assigned_truck_id])
    audit_logs = relationship(
        "RentalAuditLog",
        back_populates="rental_record",
        cascade="all, delete-orphan",
        order_by="RentalAuditLog.created_at.desc(), RentalAuditLog.id.desc()",
    )
    evidences = relationship(
        "RentalEvidence",
        back_populates="rental_record",
        cascade="all, delete-orphan",
        order_by="RentalEvidence.created_at.asc(), RentalEvidence.id.asc()",
    )
    handover_notes = relationship(
        "RentalHandoverNote",
        back_populates="rental_record",
        cascade="all, delete-orphan",
        order_by="RentalHandoverNote.created_at.asc(), RentalHandoverNote.id.asc()",
    )
    completion_exceptions = relationship(
        "RentalCompletionException",
        back_populates="rental_record",
        cascade="all, delete-orphan",
        order_by="RentalCompletionException.requested_at.desc(), RentalCompletionException.id.desc()",
    )
