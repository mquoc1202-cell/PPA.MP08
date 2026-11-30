import enum
from datetime import datetime, timezone
from sqlalchemy import CheckConstraint, Column, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import relationship

from src.core.database import Base


class ServiceOrderStatus(str, enum.Enum):
    CONFIRMED = "CONFIRMED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class ServiceOrderAuditAction(str, enum.Enum):
    CREATED_CONFIRMED = "CREATED_CONFIRMED"
    NOTE_UPDATED = "NOTE_UPDATED"
    CONTACT_NOTE_UPDATED = "CONTACT_NOTE_UPDATED"
    SURCHARGE_REQUESTED = "SURCHARGE_REQUESTED"
    SURCHARGE_APPROVED = "SURCHARGE_APPROVED"
    SURCHARGE_REJECTED = "SURCHARGE_REJECTED"
    CANCELLATION_REQUESTED = "CANCELLATION_REQUESTED"
    CANCELLATION_REQUEST_REJECTED = "CANCELLATION_REQUEST_REJECTED"
    CANCELLED = "CANCELLED"
    WAREHOUSE_LOT_COMPLETED = "WAREHOUSE_LOT_COMPLETED"  # WHS-06
    FINANCE_EXCEPTION_APPROVED = "FINANCE_EXCEPTION_APPROVED"  # PAY-01
    PAYMENT_RECORDED = "PAYMENT_RECORDED"  # PAY-02
    PAYMENT_REVERSED = "PAYMENT_REVERSED"  # PAY-03
    PAYMENT_DUE_DATE_UPDATED = "PAYMENT_DUE_DATE_UPDATED"  # PAY-04


class ServiceOrder(Base):
    """
    SQLAlchemy Model for SAL-06 Confirmed Service Order (BR-01, BR-02, BR-05, BR-13, BR-16).
    Canonical constraints cited from data-model.md:
    - ServiceOrder.order_code: String(30), UNIQUE, NOT NULL, INDEX
    - ServiceOrder.service_request_id: Integer FK -> service_requests.id (ON DELETE RESTRICT), UNIQUE, NOT NULL, INDEX
    - ServiceOrder.quote_id: Integer FK -> quotes.id (ON DELETE RESTRICT), UNIQUE, NOT NULL, INDEX
    - ServiceOrder.customer_id: Integer FK -> customers.id (ON DELETE RESTRICT), NOT NULL, INDEX
    - ServiceOrder.customer_snapshot_id: Integer FK -> order_customer_snapshots.id (ON DELETE RESTRICT), UNIQUE, NOT NULL
    - ServiceOrder.service_type: String(20), NOT NULL, CHECK IN ('FREIGHT', 'RENTAL', 'WAREHOUSE')
    - ServiceOrder.status: String(20), NOT NULL, DEFAULT 'CONFIRMED', CHECK IN ('CONFIRMED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED'), INDEX
    - ServiceOrder.operational_status: String(30), NOT NULL
    - ServiceOrder.locked_quote_code: String(30), NOT NULL
    - ServiceOrder.locked_quote_version: Integer, NOT NULL, >= 1
    - ServiceOrder.locked_amount_vnd: Integer, NOT NULL, CHECK > 0
    - ServiceOrder.scope_summary: String(1000), NOT NULL
    - ServiceOrder.committed_schedule_summary: String(300), NOT NULL
    - ServiceOrder.conditions: String(2000), NOT NULL
    - ServiceOrder.service_snapshot_json: Text, NOT NULL
    - ServiceOrder.payment_due_date: Date, NOT NULL, INDEX
    - ServiceOrder.linked_trip_id / linked_rental_id / linked_warehouse_lot_id: Integer FK, NULLABLE, UNIQUE
    - ServiceOrder.confirmed_by_user_id: Integer FK -> users.id (ON DELETE SET NULL), NULLABLE
    - ServiceOrder.confirmed_by_username: String(50), NOT NULL
    - ServiceOrder.confirmed_at: DateTime, NOT NULL, UTC naive, INDEX
    - ServiceOrder.version: Integer, NOT NULL, default 1
    """

    __tablename__ = "service_orders"
    __table_args__ = (
        CheckConstraint(
            "service_type IN ('FREIGHT', 'RENTAL', 'WAREHOUSE')",
            name="ck_service_order_service_type_valid",
        ),
        CheckConstraint(
            "status IN ('CONFIRMED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED')",
            name="ck_service_order_status_valid",
        ),
        CheckConstraint("locked_quote_version >= 1", name="ck_service_order_quote_ver_pos"),
        CheckConstraint("locked_amount_vnd > 0", name="ck_service_order_amount_pos"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    order_code = Column(String(30), nullable=False, unique=True, index=True)
    service_request_id = Column(
        Integer,
        ForeignKey("service_requests.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
        index=True,
    )
    quote_id = Column(
        Integer,
        ForeignKey("quotes.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
        index=True,
    )
    customer_id = Column(
        Integer,
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    customer_snapshot_id = Column(
        Integer,
        ForeignKey("order_customer_snapshots.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    service_type = Column(String(20), nullable=False)
    status = Column(String(20), nullable=False, default=ServiceOrderStatus.CONFIRMED.value, index=True)
    operational_status = Column(String(30), nullable=False)
    locked_quote_code = Column(String(30), nullable=False)
    locked_quote_version = Column(Integer, nullable=False)
    locked_amount_vnd = Column(Integer, nullable=False)
    scope_summary = Column(String(1000), nullable=False)
    committed_schedule_summary = Column(String(300), nullable=False)
    conditions = Column(String(2000), nullable=False)
    service_snapshot_json = Column(Text, nullable=False)
    payment_due_date = Column(Date, nullable=False, index=True)
    linked_trip_id = Column(
        Integer,
        ForeignKey("trips.id", ondelete="RESTRICT"),
        nullable=True,
        unique=True,
    )
    linked_rental_id = Column(
        Integer,
        ForeignKey("rental_records.id", ondelete="RESTRICT"),
        nullable=True,
        unique=True,
    )
    linked_warehouse_lot_id = Column(
        Integer,
        ForeignKey("warehouse_lots.id", ondelete="RESTRICT"),
        nullable=True,
        unique=True,
    )
    confirmed_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    confirmed_by_username = Column(String(50), nullable=False)
    confirmed_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )
    contact_notes = Column(String(2000), nullable=True)
    contact_updated_by_username = Column(String(50), nullable=True)
    contact_updated_at = Column(DateTime, nullable=True)
    collected_amount_vnd = Column(Integer, nullable=False, default=0)
    cancelled_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    cancelled_by_username = Column(String(50), nullable=True)
    cancelled_at = Column(DateTime, nullable=True)
    cancellation_reason = Column(String(500), nullable=True)
    version = Column(Integer, nullable=False, default=1)

    service_request = relationship("ServiceRequest", foreign_keys=[service_request_id])
    quote = relationship("Quote", foreign_keys=[quote_id])
    customer = relationship("Customer", foreign_keys=[customer_id])
    customer_snapshot = relationship("OrderCustomerSnapshot", foreign_keys=[customer_snapshot_id])
    trip = relationship("Trip", foreign_keys=[linked_trip_id])
    rental_record = relationship("RentalRecord", foreign_keys=[linked_rental_id])
    warehouse_lot = relationship("WarehouseLot", foreign_keys=[linked_warehouse_lot_id])
    lines = relationship(
        "ServiceOrderLine",
        back_populates="service_order",
        cascade="all, delete-orphan",
        order_by="ServiceOrderLine.line_order.asc(), ServiceOrderLine.id.asc()",
    )
    contact_history = relationship(
        "ServiceOrderContactNote",
        back_populates="service_order",
        cascade="all, delete-orphan",
        order_by="ServiceOrderContactNote.actual_contact_at.desc(), ServiceOrderContactNote.id.desc()",
    )
    surcharges = relationship(
        "ServiceOrderSurcharge",
        back_populates="service_order",
        cascade="all, delete-orphan",
        order_by="ServiceOrderSurcharge.requested_at.desc(), ServiceOrderSurcharge.id.desc()",
    )
    cancellation_requests = relationship(
        "ServiceOrderCancellationRequest",
        back_populates="service_order",
        cascade="all, delete-orphan",
        order_by="ServiceOrderCancellationRequest.requested_at.desc(), ServiceOrderCancellationRequest.id.desc()",
    )
    financial_exceptions = relationship(
        "CancellationFinancialException",
        back_populates="service_order",
        order_by="CancellationFinancialException.approved_at.desc(), CancellationFinancialException.id.desc()",
    )
    payment_transactions = relationship(
        "PaymentTransaction",
        back_populates="service_order",
        order_by="PaymentTransaction.recorded_at.desc(), PaymentTransaction.id.desc()",
    )
    due_date_logs = relationship(
        "PaymentDueDateAuditLog",
        back_populates="service_order",
        cascade="all, delete-orphan",
        order_by="PaymentDueDateAuditLog.created_at.desc(), PaymentDueDateAuditLog.id.desc()",
    )
    audit_logs = relationship(
        "ServiceOrderAuditLog",
        back_populates="service_order",
        cascade="all, delete-orphan",
        order_by="ServiceOrderAuditLog.created_at.desc(), ServiceOrderAuditLog.id.desc()",
    )


class ServiceOrderLine(Base):
    """
    Immutable snapshot of accepted fee lines attached to a confirmed ServiceOrder.
    Cites data-model.md ServiceOrderLine fields.
    """

    __tablename__ = "service_order_lines"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    service_order_id = Column(
        Integer,
        ForeignKey("service_orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    line_order = Column(Integer, nullable=False)
    description = Column(String(300), nullable=False)
    unit = Column(String(50), nullable=False)
    quantity = Column(Numeric(14, 4, asdecimal=True), nullable=False)
    unit_price_vnd = Column(Integer, nullable=False)
    line_amount_vnd = Column(Integer, nullable=False)
    notes = Column(String(500), nullable=True)

    service_order = relationship("ServiceOrder", back_populates="lines")


class ServiceOrderContactNote(Base):
    """
    Immutable SAL-07 / TPL-SAL-002 / BR-17 contact note & coordination log on a ServiceOrder.
    Canonical constraints cited from data-model.md:
    - ServiceOrderContactNote.service_order_id: Integer FK -> service_orders.id (ON DELETE CASCADE), NOT NULL, INDEX
    - ServiceOrderContactNote.entry_type: String(30), NOT NULL, CHECK IN ('CONTACT_NOTE', 'CHANGE_COORDINATION')
    - ServiceOrderContactNote.contact_channel: String(20), NOT NULL, CHECK IN ('PHONE', 'EMAIL', 'MEETING', 'INTERNAL', 'OTHER')
    - ServiceOrderContactNote.content: String(2000), NOT NULL
    - ServiceOrderContactNote.reason: String(500), NULLABLE
    - ServiceOrderContactNote.impact_summary: String(500), NULLABLE
    - ServiceOrderContactNote.previous_note_snapshot: String(2000), NULLABLE
    - ServiceOrderContactNote.actual_contact_at: DateTime, NOT NULL
    - ServiceOrderContactNote.actor_user_id: Integer FK -> users.id (ON DELETE SET NULL), NULLABLE
    - ServiceOrderContactNote.actor_username: String(50), NOT NULL
    - ServiceOrderContactNote.created_at: DateTime, NOT NULL, INDEX
    """

    __tablename__ = "service_order_contact_notes"
    __table_args__ = (
        CheckConstraint(
            "entry_type IN ('CONTACT_NOTE', 'CHANGE_COORDINATION')",
            name="ck_service_order_contact_entry_type_valid",
        ),
        CheckConstraint(
            "contact_channel IN ('PHONE', 'EMAIL', 'MEETING', 'INTERNAL', 'OTHER')",
            name="ck_service_order_contact_channel_valid",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    service_order_id = Column(
        Integer,
        ForeignKey("service_orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    entry_type = Column(String(30), nullable=False, default="CONTACT_NOTE")
    contact_channel = Column(String(20), nullable=False, default="PHONE")
    content = Column(String(2000), nullable=False)
    reason = Column(String(500), nullable=True)
    impact_summary = Column(String(500), nullable=True)
    previous_note_snapshot = Column(String(2000), nullable=True)
    actual_contact_at = Column(DateTime, nullable=False)
    actor_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_username = Column(String(50), nullable=False)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )

    service_order = relationship("ServiceOrder", back_populates="contact_history")


class ServiceOrderAuditLog(Base):
    """
    Immutable BR-17 audit trail for ServiceOrder lifecycle actions.
    Cites data-model.md ServiceOrderAuditLog fields.
    """

    __tablename__ = "service_order_audit_logs"
    __table_args__ = (
        CheckConstraint(
            "action IN ('CREATED_CONFIRMED', 'NOTE_UPDATED', 'CONTACT_NOTE_UPDATED', 'SURCHARGE_REQUESTED', 'SURCHARGE_APPROVED', 'SURCHARGE_REJECTED', 'CANCELLATION_REQUESTED', 'CANCELLATION_REQUEST_REJECTED', 'CANCELLED', 'WAREHOUSE_LOT_COMPLETED', 'FINANCE_EXCEPTION_APPROVED', 'PAYMENT_RECORDED', 'PAYMENT_REVERSED', 'PAYMENT_DUE_DATE_UPDATED')",
            name="ck_service_order_audit_action_valid",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    service_order_id = Column(
        Integer,
        ForeignKey("service_orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    action = Column(String(30), nullable=False)
    previous_status = Column(String(20), nullable=True)
    new_status = Column(String(20), nullable=False)
    actor_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_username = Column(String(50), nullable=False)
    reason = Column(String(500), nullable=True)
    change_summary = Column(String(1000), nullable=True)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )

    service_order = relationship("ServiceOrder", back_populates="audit_logs")
