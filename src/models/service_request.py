import enum
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship
from src.core.database import Base


class RequestSource(str, enum.Enum):
    WEBSITE = "WEBSITE"
    INTERNAL = "INTERNAL"


class ServiceRequestStatus(str, enum.Enum):
    NEW = "NEW"
    CLARIFYING = "CLARIFYING"
    QUOTING = "QUOTING"
    CONFIRMED = "CONFIRMED"
    CLOSED_LOST = "CLOSED_LOST"


class ServiceRequest(Base):
    """
    SQLAlchemy Model for ServiceRequest (PUB-02).
    Canonical constraints cited from data-model.md:
    - ServiceRequest.id: Integer PK, Auto-increment
    - ServiceRequest.request_code: String(30), NOT NULL, UNIQUE, INDEX (immutable BR-01)
    - ServiceRequest.service_type: String(20), NOT NULL, CHECK IN ('FREIGHT', 'RENTAL', 'WAREHOUSE')
    - ServiceRequest.source: String(20), NOT NULL, DEFAULT 'WEBSITE', CHECK IN ('WEBSITE', 'INTERNAL')
    - ServiceRequest.status: String(20), NOT NULL, DEFAULT 'NEW', CHECK IN ('NEW', 'CLARIFYING', 'QUOTING', 'CONFIRMED', 'CLOSED_LOST')
    - ServiceRequest.customer_name: String(200), NOT NULL, length 1..200
    - ServiceRequest.contact_name: String(200), NOT NULL, length 1..200
    - ServiceRequest.phone_raw: String(30), NOT NULL
    - ServiceRequest.phone_normalized: String(20), NOT NULL, INDEX
    - ServiceRequest.email: String(200), NULLABLE
    - ServiceRequest.notes: String(2000), NULLABLE
    - ServiceRequest.consent_accepted: Boolean, NOT NULL, CHECK consent_accepted = 1
    - ServiceRequest.consent_at: DateTime, NOT NULL, UTC
    - ServiceRequest.submission_key: String(64), NOT NULL, UNIQUE, INDEX
    - ServiceRequest.client_ip: String(64), NULLABLE, INDEX (internal rate-limit tracking only; omitted from public DTOs)
    - ServiceRequest.service_details_json: Text, NOT NULL
    - ServiceRequest.created_at: DateTime, NOT NULL, UTC, INDEX
    - ServiceRequest.updated_at: DateTime, NOT NULL, UTC
    """

    __tablename__ = "service_requests"
    __table_args__ = (
        CheckConstraint(
            "service_type IN ('FREIGHT', 'RENTAL', 'WAREHOUSE')",
            name="ck_service_request_service_type_valid",
        ),
        CheckConstraint(
            "source IN ('WEBSITE', 'INTERNAL')",
            name="ck_service_request_source_valid",
        ),
        CheckConstraint(
            "status IN ('NEW', 'CLARIFYING', 'QUOTING', 'CONFIRMED', 'CLOSED_LOST')",
            name="ck_service_request_status_valid",
        ),
        CheckConstraint(
            "length(customer_name) >= 1 AND length(customer_name) <= 200",
            name="ck_service_request_customer_name_len",
        ),
        CheckConstraint(
            "length(contact_name) >= 1 AND length(contact_name) <= 200",
            name="ck_service_request_contact_name_len",
        ),
        CheckConstraint(
            "consent_accepted = 1",
            name="ck_service_request_consent_accepted",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    request_code = Column(String(30), nullable=False, unique=True, index=True)
    service_type = Column(String(20), nullable=False, index=True)
    source = Column(String(20), nullable=False, default=RequestSource.WEBSITE.value)
    status = Column(String(20), nullable=False, default=ServiceRequestStatus.NEW.value, index=True)
    customer_name = Column(String(200), nullable=False)
    contact_name = Column(String(200), nullable=False)
    phone_raw = Column(String(30), nullable=False)
    phone_normalized = Column(String(20), nullable=False, index=True)
    email = Column(String(200), nullable=True)
    notes = Column(String(2000), nullable=True)
    consent_accepted = Column(Boolean, nullable=False, default=True)
    consent_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    submission_key = Column(String(64), nullable=False, unique=True, index=True)
    client_ip = Column(String(64), nullable=True, index=True)
    service_details_json = Column(Text, nullable=False)
    order_code = Column(String(30), nullable=True, unique=True, index=True)
    linked_trip_id = Column(
        Integer,
        ForeignKey("trips.id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
        index=True,
    )
    customer_id = Column(
        Integer,
        ForeignKey("customers.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    assigned_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    linked_from_request_id = Column(
        Integer,
        ForeignKey("service_requests.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    closed_reason = Column(String(500), nullable=True)
    version = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    lot_lines = relationship(
        "RequestLotLine",
        back_populates="service_request",
        cascade="all, delete-orphan",
        order_by="RequestLotLine.id.asc()",
    )
    trip = relationship("Trip", foreign_keys=[linked_trip_id])
    customer = relationship("Customer", back_populates="service_requests", foreign_keys=[customer_id])
    assigned_user = relationship("User", foreign_keys=[assigned_user_id])
    clarifications = relationship(
        "ServiceRequestClarification",
        back_populates="service_request",
        cascade="all, delete-orphan",
        order_by="ServiceRequestClarification.created_at.desc(), ServiceRequestClarification.id.desc()",
    )
    audit_logs = relationship(
        "ServiceRequestAuditLog",
        back_populates="service_request",
        cascade="all, delete-orphan",
        order_by="ServiceRequestAuditLog.created_at.desc(), ServiceRequestAuditLog.id.desc()",
    )
    assignment_logs = relationship(
        "ServiceRequestAssignmentLog",
        back_populates="service_request",
        cascade="all, delete-orphan",
        order_by="ServiceRequestAssignmentLog.created_at.desc(), ServiceRequestAssignmentLog.id.desc()",
    )
    communication_logs = relationship(
        "ServiceRequestCommunicationLog",
        back_populates="service_request",
        cascade="all, delete-orphan",
        order_by="ServiceRequestCommunicationLog.actual_contact_at.asc(), ServiceRequestCommunicationLog.id.asc()",
    )


class RequestLotLine(Base):
    """
    SQLAlchemy Model for RequestLotLine (WAREHOUSE service requests per BR-10).
    Canonical constraints cited from data-model.md:
    - RequestLotLine.id: Integer PK, Auto-increment
    - RequestLotLine.service_request_id: Integer FK -> service_requests.id (ON DELETE CASCADE), NOT NULL, INDEX
    - RequestLotLine.item_description: String(200), NULLABLE
    - RequestLotLine.counting_unit: String(30), NOT NULL, length 1..30
    - RequestLotLine.quantity: Integer, NOT NULL, CHECK quantity > 0
    """

    __tablename__ = "request_lot_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_request_lot_line_quantity_positive"),
        CheckConstraint(
            "length(counting_unit) >= 1 AND length(counting_unit) <= 30",
            name="ck_request_lot_line_unit_len",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    service_request_id = Column(
        Integer,
        ForeignKey("service_requests.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    item_description = Column(String(200), nullable=True)
    counting_unit = Column(String(30), nullable=False)
    quantity = Column(Integer, nullable=False)

    service_request = relationship("ServiceRequest", back_populates="lot_lines")
