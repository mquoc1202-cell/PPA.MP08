import enum
from datetime import datetime, timezone
from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from src.core.database import Base


class QuoteStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    SENT = "SENT"
    SUPERSEDED = "SUPERSEDED"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"


class Quote(Base):
    """
    SQLAlchemy Model for SAL-04 Service Quotation (POL-SAL-001 / TPL-SAL-001 / BR-01..BR-04).
    Canonical constraints cited from data-model.md:
    - Quote.quote_code: String(30), UNIQUE, NOT NULL, INDEX
    - Quote.service_request_id: Integer FK -> service_requests.id (ON DELETE RESTRICT), NOT NULL, INDEX
    - Quote.customer_id: Integer FK -> customers.id (ON DELETE RESTRICT), NOT NULL, INDEX
    - Quote.version_number: Integer, NOT NULL, >= 1 (unique per service_request_id)
    - Quote.service_type: String(20), NOT NULL, CHECK IN ('FREIGHT', 'RENTAL', 'WAREHOUSE')
    - Quote.status: String(20), NOT NULL, CHECK IN ('DRAFT', 'SENT', 'SUPERSEDED', 'ACCEPTED', 'REJECTED'), INDEX
    - Quote.scope_summary: String(1000), NOT NULL, length 3..1000
    - Quote.expected_schedule_summary: String(300), NOT NULL, length 3..300
    - Quote.valid_until: Date, NOT NULL, INDEX
    - Quote.conditions: String(2000), NOT NULL, length 3..2000
    - Quote.internal_notes: String(2000), NULLABLE
    - Quote.total_amount_vnd: Integer, NOT NULL, >= 1 (BR-03 exact rounded VND)
    - Quote.version: Integer, NOT NULL, default 1 (optimistic concurrency)
    """

    __tablename__ = "quotes"
    __table_args__ = (
        UniqueConstraint("service_request_id", "version_number", name="uq_quote_request_version"),
        CheckConstraint("service_type IN ('FREIGHT', 'RENTAL', 'WAREHOUSE')", name="ck_quote_service_type_valid"),
        CheckConstraint(
            "status IN ('DRAFT', 'SENT', 'SUPERSEDED', 'ACCEPTED', 'REJECTED')",
            name="ck_quote_status_valid",
        ),
        CheckConstraint("version_number >= 1", name="ck_quote_version_number_pos"),
        CheckConstraint("total_amount_vnd >= 1", name="ck_quote_total_pos"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    quote_code = Column(String(30), nullable=False, unique=True, index=True)
    service_request_id = Column(
        Integer,
        ForeignKey("service_requests.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    customer_id = Column(
        Integer,
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    version_number = Column(Integer, nullable=False)
    service_type = Column(String(20), nullable=False)
    status = Column(String(20), nullable=False, default=QuoteStatus.DRAFT.value, index=True)
    scope_summary = Column(String(1000), nullable=False)
    expected_schedule_summary = Column(String(300), nullable=False)
    valid_until = Column(Date, nullable=False, index=True)
    conditions = Column(String(2000), nullable=False)
    internal_notes = Column(String(2000), nullable=True)
    total_amount_vnd = Column(Integer, nullable=False)
    version = Column(Integer, nullable=False, default=1)
    created_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_by_username = Column(String(50), nullable=False)
    issued_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    issued_by_username = Column(String(50), nullable=True)
    issued_at = Column(DateTime, nullable=True)
    parent_quote_id = Column(Integer, ForeignKey("quotes.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )
    updated_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    service_request = relationship("ServiceRequest", foreign_keys=[service_request_id])
    customer = relationship("Customer", foreign_keys=[customer_id])
    parent_quote = relationship("Quote", remote_side=[id], foreign_keys=[parent_quote_id])
    feedback = relationship(
        "QuoteFeedback",
        back_populates="quote",
        uselist=False,
        cascade="all, delete-orphan",
    )
    lines = relationship(
        "QuoteLine",
        back_populates="quote",
        cascade="all, delete-orphan",
        order_by="QuoteLine.line_order.asc(), QuoteLine.id.asc()",
    )
    audit_logs = relationship(
        "QuoteAuditLog",
        back_populates="quote",
        cascade="all, delete-orphan",
        order_by="QuoteAuditLog.created_at.desc(), QuoteAuditLog.id.desc()",
    )


class QuoteLine(Base):
    """
    SQLAlchemy Model for QuoteLine (BR-03 exact Decimal quantity -> integer VND rounding).
    Canonical constraints cited from data-model.md:
    - QuoteLine.quote_id: Integer FK -> quotes.id (ON DELETE CASCADE), NOT NULL, INDEX
    - QuoteLine.line_order: Integer, NOT NULL, >= 1
    - QuoteLine.description: String(300), NOT NULL, length 1..300
    - QuoteLine.unit: String(50), NOT NULL, length 1..50
    - QuoteLine.quantity: Numeric(14, 4, asdecimal=True), NOT NULL, CHECK > 0
    - QuoteLine.unit_price_vnd: Integer, NOT NULL, CHECK >= 0
    - QuoteLine.line_amount_vnd: Integer, NOT NULL, CHECK >= 0
    - QuoteLine.notes: String(500), NULLABLE
    """

    __tablename__ = "quote_lines"
    __table_args__ = (
        CheckConstraint("line_order >= 1", name="ck_quote_line_order_pos"),
        CheckConstraint("quantity > 0", name="ck_quote_line_qty_pos"),
        CheckConstraint("unit_price_vnd >= 0", name="ck_quote_line_price_nonneg"),
        CheckConstraint("line_amount_vnd >= 0", name="ck_quote_line_amount_nonneg"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    quote_id = Column(
        Integer,
        ForeignKey("quotes.id", ondelete="CASCADE"),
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

    quote = relationship("Quote", back_populates="lines")
