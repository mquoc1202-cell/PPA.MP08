import enum
from datetime import datetime, timezone
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from src.core.database import Base


class WarehouseAuditAction(str, enum.Enum):
    LOT_CREATED = "LOT_CREATED"
    LOT_PREPARED = "LOT_PREPARED"
    LOT_UPDATED = "LOT_UPDATED"
    LINE_ADDED = "LINE_ADDED"
    LINE_UPDATED = "LINE_UPDATED"
    LOT_IN_STORAGE = "LOT_IN_STORAGE"
    LOT_COMPLETED = "LOT_COMPLETED"
    LOT_CANCELLED = "LOT_CANCELLED"
    RECEIPT_DRAFT_CREATED = "RECEIPT_DRAFT_CREATED"
    RECEIPT_DRAFT_UPDATED = "RECEIPT_DRAFT_UPDATED"
    RECEIPT_CANCELLED = "RECEIPT_CANCELLED"
    RECEIPT_POSTED = "RECEIPT_POSTED"
    RELEASE_DRAFT_CREATED = "RELEASE_DRAFT_CREATED"
    RELEASE_DRAFT_UPDATED = "RELEASE_DRAFT_UPDATED"
    RELEASE_CANCELLED = "RELEASE_CANCELLED"
    RELEASE_POSTED = "RELEASE_POSTED"
    ADJUSTMENT_REQUESTED = "ADJUSTMENT_REQUESTED"
    ADJUSTMENT_APPROVED = "ADJUSTMENT_APPROVED"
    ADJUSTMENT_REJECTED = "ADJUSTMENT_REJECTED"


class WarehouseLotAuditLog(Base):
    """
    Immutable BR-17 audit trail for WHS-01..WHS-06 WarehouseLot lifecycle operations.
    Canonical constraints cited from specs/027-warehouse-lot-creation/data-model.md,
    specs/028-warehouse-inbound-receipt/data-model.md,
    specs/029-warehouse-outbound-release/data-model.md,
    and specs/031-warehouse-document-adjustment/data-model.md.
    """

    __tablename__ = "warehouse_lot_audits"
    __table_args__ = (
        CheckConstraint(
            "action IN ('LOT_CREATED', 'LOT_PREPARED', 'LOT_UPDATED', 'LINE_ADDED', 'LINE_UPDATED', 'LOT_IN_STORAGE', 'LOT_COMPLETED', 'LOT_CANCELLED', 'RECEIPT_DRAFT_CREATED', 'RECEIPT_DRAFT_UPDATED', 'RECEIPT_CANCELLED', 'RECEIPT_POSTED', 'RELEASE_DRAFT_CREATED', 'RELEASE_DRAFT_UPDATED', 'RELEASE_CANCELLED', 'RELEASE_POSTED', 'ADJUSTMENT_REQUESTED', 'ADJUSTMENT_APPROVED', 'ADJUSTMENT_REJECTED')",
            name="ck_warehouse_lot_audit_action_valid",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    warehouse_lot_id = Column(
        Integer,
        ForeignKey("warehouse_lots.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    action = Column(String(40), nullable=False)
    previous_status = Column(String(20), nullable=True)
    new_status = Column(String(20), nullable=False)
    actor_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_username = Column(String(50), nullable=False)
    actor_role = Column(String(20), nullable=False)
    change_summary = Column(String(1500), nullable=False)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )

    warehouse_lot = relationship("WarehouseLot", back_populates="audit_logs")
