import enum
from datetime import datetime, timezone
from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
)
from sqlalchemy.orm import relationship
from src.core.database import Base


class CustomerType(str, enum.Enum):
    INDIVIDUAL = "INDIVIDUAL"
    BUSINESS = "BUSINESS"


class CustomerStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


class Customer(Base):
    """
    SQLAlchemy Model for Customer Profile (SAL-01).
    Canonical constraints cited from data-model.md:
    - Customer.id: Integer PK, Auto-increment
    - Customer.customer_code: String(30), NOT NULL, UNIQUE, INDEX (immutable BR-01)
    - Customer.customer_type: String(20), NOT NULL, CHECK IN ('INDIVIDUAL', 'BUSINESS')
    - Customer.name: String(200), NOT NULL, length 1..200
    - Customer.contact_name: String(200), NOT NULL, length 1..200
    - Customer.phone_raw: String(30), NOT NULL
    - Customer.phone_normalized: String(20), NOT NULL, INDEX
    - Customer.email: String(200), NULLABLE, INDEX
    - Customer.address: String(300), NULLABLE
    - Customer.notes: String(2000), NULLABLE
    - Customer.status: String(20), NOT NULL, DEFAULT 'ACTIVE', CHECK IN ('ACTIVE', 'INACTIVE'), INDEX
    - Customer.version: Integer, NOT NULL, DEFAULT 1 (optimistic concurrency lock)
    - Customer.created_by_user_id: Integer FK -> users.id (ON DELETE SET NULL), NULLABLE
    - Customer.updated_by_username: String(50), NULLABLE
    - Customer.created_at / updated_at: DateTime, NOT NULL, UTC
    """

    __tablename__ = "customers"
    __table_args__ = (
        CheckConstraint(
            "customer_type IN ('INDIVIDUAL', 'BUSINESS')",
            name="ck_customer_type_valid",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'INACTIVE')",
            name="ck_customer_status_valid",
        ),
        CheckConstraint(
            "length(name) >= 1 AND length(name) <= 200",
            name="ck_customer_name_len",
        ),
        CheckConstraint(
            "length(contact_name) >= 1 AND length(contact_name) <= 200",
            name="ck_customer_contact_name_len",
        ),
        CheckConstraint("version >= 1", name="ck_customer_version_positive"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    customer_code = Column(String(30), nullable=False, unique=True, index=True)
    customer_type = Column(String(20), nullable=False, default=CustomerType.BUSINESS.value)
    name = Column(String(200), nullable=False)
    contact_name = Column(String(200), nullable=False)
    phone_raw = Column(String(30), nullable=False)
    phone_normalized = Column(String(20), nullable=False, index=True)
    email = Column(String(200), nullable=True, index=True)
    address = Column(String(300), nullable=True)
    notes = Column(String(2000), nullable=True)
    status = Column(String(20), nullable=False, default=CustomerStatus.ACTIVE.value, index=True)
    version = Column(Integer, nullable=False, default=1)
    created_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_by_username = Column(String(50), nullable=True)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    service_requests = relationship(
        "ServiceRequest",
        back_populates="customer",
        order_by="ServiceRequest.created_at.desc()",
    )
    order_snapshots = relationship(
        "OrderCustomerSnapshot",
        back_populates="customer",
        order_by="OrderCustomerSnapshot.created_at.desc()",
    )
    audit_logs = relationship(
        "CustomerAuditLog",
        back_populates="customer",
        cascade="all, delete-orphan",
        order_by="CustomerAuditLog.created_at.desc(), CustomerAuditLog.id.desc()",
    )
