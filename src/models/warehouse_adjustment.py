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


class AdjustmentType(str, enum.Enum):
    INBOUND_DECREASE = "INBOUND_DECREASE"
    OUTBOUND_RETURN = "OUTBOUND_RETURN"


class AdjustmentStatus(str, enum.Enum):
    PENDING = "PENDING"
    POSTED = "POSTED"
    REJECTED = "REJECTED"


class WarehouseAdjustmentReceipt(Base):
    """
    SQLAlchemy model for WHS-05 Document Adjustment (ADJ-YYYYMMDD-XXXXXX).
    Canonical constraints cited from specs/031-warehouse-document-adjustment/data-model.md.
    """

    __tablename__ = "warehouse_adjustment_receipts"
    __table_args__ = (
        CheckConstraint(
            "adjustment_type IN ('INBOUND_DECREASE', 'OUTBOUND_RETURN')",
            name="ck_whs_adj_type_valid",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'POSTED', 'REJECTED')",
            name="ck_whs_adj_status_valid",
        ),
        CheckConstraint(
            "adjustment_quantity > 0",
            name="ck_whs_adj_qty_pos",
        ),
        CheckConstraint(
            "evidence_size_bytes IS NULL OR (evidence_size_bytes > 0 AND evidence_size_bytes <= 5242880)",
            name="ck_whs_adj_evidence_size",
        ),
        CheckConstraint(
            "("
            "adjustment_type = 'INBOUND_DECREASE' "
            "AND source_inbound_receipt_id IS NOT NULL "
            "AND source_inbound_line_id IS NOT NULL "
            "AND source_outbound_receipt_id IS NULL "
            "AND source_outbound_line_id IS NULL"
            ") OR ("
            "adjustment_type = 'OUTBOUND_RETURN' "
            "AND source_outbound_receipt_id IS NOT NULL "
            "AND source_outbound_line_id IS NOT NULL "
            "AND source_inbound_receipt_id IS NULL "
            "AND source_inbound_line_id IS NULL"
            ")",
            name="ck_whs_adj_source_consistency",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    adjustment_code = Column(String(30), nullable=False, unique=True, index=True)
    warehouse_lot_id = Column(
        Integer,
        ForeignKey("warehouse_lots.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    service_order_id = Column(
        Integer,
        ForeignKey("service_orders.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    adjustment_type = Column(String(30), nullable=False)
    source_inbound_receipt_id = Column(
        Integer,
        ForeignKey("warehouse_inbound_receipts.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    source_inbound_line_id = Column(
        Integer,
        ForeignKey("warehouse_inbound_receipt_lines.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    source_outbound_receipt_id = Column(
        Integer,
        ForeignKey("warehouse_outbound_receipts.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    source_outbound_line_id = Column(
        Integer,
        ForeignKey("warehouse_outbound_receipt_lines.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    warehouse_lot_line_id = Column(
        Integer,
        ForeignKey("warehouse_lot_lines.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    item_code_snapshot = Column(String(60), nullable=False)
    item_description_snapshot = Column(String(300), nullable=False)
    counting_unit_snapshot = Column(String(30), nullable=False)
    adjustment_quantity = Column(Integer, nullable=False)
    status = Column(
        String(20),
        nullable=False,
        default=AdjustmentStatus.PENDING.value,
        index=True,
    )
    reason = Column(String(1000), nullable=False)
    evidence_orig_filename = Column(String(255), nullable=True)
    evidence_stored_filename = Column(String(255), nullable=True)
    evidence_mime_type = Column(String(100), nullable=True)
    evidence_size_bytes = Column(Integer, nullable=True)

    requested_at = Column(DateTime, nullable=False)
    requested_by_user_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    requested_by_username = Column(String(50), nullable=False)
    request_idempotency_key = Column(String(80), nullable=True, index=True)

    decided_by_user_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decided_by_username = Column(String(50), nullable=True)
    decided_at = Column(DateTime, nullable=True)
    decision_note = Column(String(1000), nullable=True)
    decision_idempotency_key = Column(String(80), nullable=True, index=True)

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

    warehouse_lot = relationship(
        "WarehouseLot",
        back_populates="adjustment_receipts",
        foreign_keys=[warehouse_lot_id],
    )
    service_order = relationship("ServiceOrder", foreign_keys=[service_order_id])
    warehouse_lot_line = relationship(
        "WarehouseLotLine", foreign_keys=[warehouse_lot_line_id]
    )
    source_inbound_receipt = relationship(
        "WarehouseInboundReceipt", foreign_keys=[source_inbound_receipt_id]
    )
    source_inbound_line = relationship(
        "WarehouseInboundReceiptLine", foreign_keys=[source_inbound_line_id]
    )
    source_outbound_receipt = relationship(
        "WarehouseOutboundReceipt", foreign_keys=[source_outbound_receipt_id]
    )
    source_outbound_line = relationship(
        "WarehouseOutboundReceiptLine", foreign_keys=[source_outbound_line_id]
    )
