import enum
from datetime import datetime, timezone
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from src.core.database import Base


class OrderCancellationRequestStatus(str, enum.Enum):
    PENDING_REVIEW = "PENDING_REVIEW"
    EXECUTED = "EXECUTED"
    REJECTED = "REJECTED"


class ServiceOrderCancellationRequest(Base):
    """
    SQLAlchemy Model for SAL-09 Pre-Execution Order Cancellation Request (TPL-SAL-002 / BR-15 / BR-17).
    Canonical constraints cited from specs/021-pre-execution-order-cancellation/data-model.md:
    - ServiceOrderCancellationRequest.cancellation_code: String(30), UNIQUE, NOT NULL, INDEX (CAN-YYYYMMDD-NNNN)
    - ServiceOrderCancellationRequest.service_order_id: Integer FK -> service_orders.id (ON DELETE CASCADE), NOT NULL, INDEX
    - ServiceOrderCancellationRequest.status: String(20), NOT NULL, DEFAULT 'PENDING_REVIEW',
      CHECK IN ('PENDING_REVIEW', 'EXECUTED', 'REJECTED'), INDEX
    - ServiceOrderCancellationRequest.reason: String(500), NOT NULL
    - ServiceOrderCancellationRequest.impact_summary: String(500), NULLABLE
    - ServiceOrderCancellationRequest.requested_by_user_id: Integer FK -> users.id (ON DELETE SET NULL), NULLABLE
    - ServiceOrderCancellationRequest.requested_by_username: String(50), NOT NULL
    - ServiceOrderCancellationRequest.requested_at: DateTime, NOT NULL, UTC naive, INDEX
    - ServiceOrderCancellationRequest.reviewed_by_user_id: Integer FK -> users.id (ON DELETE SET NULL), NULLABLE
    - ServiceOrderCancellationRequest.reviewed_by_username: String(50), NULLABLE
    - ServiceOrderCancellationRequest.review_notes: String(500), NULLABLE
    - ServiceOrderCancellationRequest.reviewed_at: DateTime, NULLABLE
    - ServiceOrderCancellationRequest.version: Integer, NOT NULL, DEFAULT 1
    """

    __tablename__ = "service_order_cancellation_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING_REVIEW', 'EXECUTED', 'REJECTED')",
            name="ck_order_cancellation_req_status_valid",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    cancellation_code = Column(String(30), nullable=False, unique=True, index=True)
    service_order_id = Column(
        Integer,
        ForeignKey("service_orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status = Column(
        String(20),
        nullable=False,
        default=OrderCancellationRequestStatus.PENDING_REVIEW.value,
        index=True,
    )
    reason = Column(String(500), nullable=False)
    impact_summary = Column(String(500), nullable=True)
    requested_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    requested_by_username = Column(String(50), nullable=False)
    requested_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )
    reviewed_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_by_username = Column(String(50), nullable=True)
    review_notes = Column(String(500), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    version = Column(Integer, nullable=False, default=1)

    service_order = relationship("ServiceOrder", back_populates="cancellation_requests")
