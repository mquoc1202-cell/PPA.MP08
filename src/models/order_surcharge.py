import enum
from datetime import datetime, timezone
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from src.core.database import Base


class SurchargeStatus(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class ServiceOrderSurcharge(Base):
    """
    SQLAlchemy Model for SAL-08 Service Order Surcharge Proposal & MGR Approval (BR-13, BR-17, NFR-07).
    Canonical constraints cited from data-model.md:
    - ServiceOrderSurcharge.surcharge_code: String(30), UNIQUE, NOT NULL, INDEX
    - ServiceOrderSurcharge.service_order_id: Integer FK -> service_orders.id (ON DELETE CASCADE), NOT NULL, INDEX
    - ServiceOrderSurcharge.service_type: String(20), NOT NULL, CHECK IN ('FREIGHT', 'RENTAL', 'WAREHOUSE')
    - ServiceOrderSurcharge.reason: String(500), NOT NULL
    - ServiceOrderSurcharge.amount_vnd: Integer, NOT NULL, CHECK > 0
    - ServiceOrderSurcharge.notes: String(1000), NULLABLE
    - ServiceOrderSurcharge.status: String(20), NOT NULL, DEFAULT 'PENDING', CHECK IN ('PENDING', 'APPROVED', 'REJECTED'), INDEX
    - ServiceOrderSurcharge.evidence_original_name: String(255), NOT NULL
    - ServiceOrderSurcharge.evidence_stored_name: String(100), NOT NULL
    - ServiceOrderSurcharge.evidence_content_type: String(100), NOT NULL
    - ServiceOrderSurcharge.evidence_size_bytes: Integer, NOT NULL, CHECK > 0
    - ServiceOrderSurcharge.requested_by_user_id / requested_by_username / requested_by_role / requested_at
    - ServiceOrderSurcharge.reviewed_by_user_id / reviewed_by_username / review_notes / reviewed_at
    - ServiceOrderSurcharge.version: Integer, NOT NULL, DEFAULT 1
    """

    __tablename__ = "service_order_surcharges"
    __table_args__ = (
        CheckConstraint(
            "service_type IN ('FREIGHT', 'RENTAL', 'WAREHOUSE')",
            name="ck_order_surcharge_service_type_valid",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'APPROVED', 'REJECTED')",
            name="ck_order_surcharge_status_valid",
        ),
        CheckConstraint("amount_vnd > 0", name="ck_order_surcharge_amount_pos"),
        CheckConstraint("evidence_size_bytes > 0", name="ck_order_surcharge_ev_size_pos"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    surcharge_code = Column(String(30), nullable=False, unique=True, index=True)
    service_order_id = Column(
        Integer,
        ForeignKey("service_orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    service_type = Column(String(20), nullable=False)
    reason = Column(String(500), nullable=False)
    amount_vnd = Column(Integer, nullable=False)
    notes = Column(String(1000), nullable=True)
    status = Column(String(20), nullable=False, default=SurchargeStatus.PENDING.value, index=True)
    evidence_original_name = Column(String(255), nullable=False)
    evidence_stored_name = Column(String(100), nullable=False)
    evidence_content_type = Column(String(100), nullable=False)
    evidence_size_bytes = Column(Integer, nullable=False)
    requested_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    requested_by_username = Column(String(50), nullable=False)
    requested_by_role = Column(String(20), nullable=False)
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

    service_order = relationship("ServiceOrder", back_populates="surcharges")
