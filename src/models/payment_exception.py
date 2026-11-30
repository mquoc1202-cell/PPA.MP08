import enum
from datetime import datetime, timezone
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import relationship

from src.core.database import Base


class CancellationExceptionStatus(str, enum.Enum):
    APPROVED = "APPROVED"


class CancellationFinancialException(Base):
    """
    SQLAlchemy Model for PAY-01 Cancelled Order Financial Exception Obligations (BR-03, BR-13, BR-17, NFR-05, NFR-12).
    Canonical constraints cited from specs/033-payment-receivable-determination/data-model.md:
    - CancellationFinancialException.exception_code: String(30), NOT NULL, UNIQUE, INDEX (EXC-YYYYMMDD-XXXXXX)
    - CancellationFinancialException.service_order_id: Integer FK -> service_orders.id (ON DELETE RESTRICT), NOT NULL, INDEX
    - CancellationFinancialException.amount_vnd: Integer, NOT NULL, CHECK (amount_vnd > 0)
    - CancellationFinancialException.status: String(20), NOT NULL, DEFAULT 'APPROVED', CHECK IN ('APPROVED')
    - CancellationFinancialException.reason: String(1000), NOT NULL
    - CancellationFinancialException.reference_note: String(500), NULLABLE
    - CancellationFinancialException.approved_by_user_id: Integer FK -> users.id (ON DELETE SET NULL), NULLABLE
    - CancellationFinancialException.approved_by_username: String(50), NOT NULL
    - CancellationFinancialException.approved_at: DateTime, NOT NULL, UTC naive, INDEX
    - CancellationFinancialException.idempotency_key: String(80), NULLABLE, INDEX
    - CancellationFinancialException.created_at: DateTime, NOT NULL, UTC naive
    """

    __tablename__ = "cancellation_financial_exceptions"
    __table_args__ = (
        CheckConstraint("amount_vnd > 0", name="ck_cancel_fin_exc_amount_pos"),
        CheckConstraint(
            "status IN ('APPROVED')",
            name="ck_cancel_fin_exc_status_valid",
        ),
        Index(
            "ix_cancel_fin_exc_order_idem",
            "service_order_id",
            "idempotency_key",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    exception_code = Column(String(30), nullable=False, unique=True, index=True)
    service_order_id = Column(
        Integer,
        ForeignKey("service_orders.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    amount_vnd = Column(Integer, nullable=False)
    status = Column(
        String(20),
        nullable=False,
        default=CancellationExceptionStatus.APPROVED.value,
    )
    reason = Column(String(1000), nullable=False)
    reference_note = Column(String(500), nullable=True)
    approved_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_by_username = Column(String(50), nullable=False)
    approved_at = Column(DateTime, nullable=False, index=True)
    idempotency_key = Column(String(80), nullable=True, index=True)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    service_order = relationship("ServiceOrder", back_populates="financial_exceptions")
