from datetime import datetime, timezone
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship
from src.core.database import Base


class OrderCustomerSnapshot(Base):
    """
    Immutable snapshot of customer contact details captured when a ServiceOrder is confirmed (BR-16 / SAL-01).
    Updating Customer profile fields later MUST NEVER silently modify rows in this table.
    Canonical constraints cited from data-model.md:
    - OrderCustomerSnapshot.id: Integer PK, Auto-increment
    - OrderCustomerSnapshot.customer_id: Integer FK -> customers.id (ON DELETE RESTRICT), NOT NULL, INDEX
    - OrderCustomerSnapshot.service_request_id: Integer FK -> service_requests.id (ON DELETE SET NULL), NULLABLE, UNIQUE, INDEX
    - OrderCustomerSnapshot.order_code: String(30), NOT NULL, UNIQUE, INDEX
    - OrderCustomerSnapshot.service_type: String(20), NOT NULL, CHECK IN ('FREIGHT', 'RENTAL', 'WAREHOUSE')
    - OrderCustomerSnapshot.order_status: String(20), NOT NULL, DEFAULT 'CONFIRMED', CHECK IN ('CONFIRMED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED')
    - OrderCustomerSnapshot.snapshot_customer_code: String(30), NOT NULL
    - OrderCustomerSnapshot.snapshot_customer_type: String(20), NOT NULL
    - OrderCustomerSnapshot.snapshot_customer_name: String(200), NOT NULL
    - OrderCustomerSnapshot.snapshot_contact_name: String(200), NOT NULL
    - OrderCustomerSnapshot.snapshot_phone: String(20), NOT NULL
    - OrderCustomerSnapshot.snapshot_email: String(200), NULLABLE
    - OrderCustomerSnapshot.snapshot_address: String(300), NULLABLE
    - OrderCustomerSnapshot.created_at: DateTime, NOT NULL, UTC
    """

    __tablename__ = "order_customer_snapshots"
    __table_args__ = (
        CheckConstraint(
            "service_type IN ('FREIGHT', 'RENTAL', 'WAREHOUSE')",
            name="ck_order_snapshot_service_type_valid",
        ),
        CheckConstraint(
            "order_status IN ('CONFIRMED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED')",
            name="ck_order_snapshot_status_valid",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    customer_id = Column(
        Integer,
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    service_request_id = Column(
        Integer,
        ForeignKey("service_requests.id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
        index=True,
    )
    order_code = Column(String(30), nullable=False, unique=True, index=True)
    service_type = Column(String(20), nullable=False)
    order_status = Column(String(20), nullable=False, default="CONFIRMED")
    snapshot_customer_code = Column(String(30), nullable=False)
    snapshot_customer_type = Column(String(20), nullable=False)
    snapshot_customer_name = Column(String(200), nullable=False)
    snapshot_contact_name = Column(String(200), nullable=False)
    snapshot_phone = Column(String(20), nullable=False)
    snapshot_email = Column(String(200), nullable=True)
    snapshot_address = Column(String(300), nullable=True)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    customer = relationship("Customer", back_populates="order_snapshots")
    service_request = relationship("ServiceRequest", foreign_keys=[service_request_id])
