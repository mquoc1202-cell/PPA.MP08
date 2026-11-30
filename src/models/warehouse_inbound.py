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
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from src.core.database import Base


class InboundReceiptStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    POSTED = "POSTED"
    CANCELLED = "CANCELLED"


class WarehouseInboundReceipt(Base):
    """
    SQLAlchemy model for WHS-02 Inbound Receipt (GRN-YYYYMMDD-XXXXXX).
    Canonical constraints cited from specs/028-warehouse-inbound-receipt/data-model.md.
    """

    __tablename__ = "warehouse_inbound_receipts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT', 'POSTED', 'CANCELLED')",
            name="ck_whs_inbound_receipt_status_valid",
        ),
        CheckConstraint(
            "evidence_size_bytes IS NULL OR (evidence_size_bytes > 0 AND evidence_size_bytes <= 5242880)",
            name="ck_whs_inbound_receipt_evidence_size",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    receipt_code = Column(String(30), nullable=False, unique=True, index=True)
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
    status = Column(
        String(20),
        nullable=False,
        default=InboundReceiptStatus.DRAFT.value,
        index=True,
    )
    received_at = Column(DateTime, nullable=False)
    handover_person = Column(String(150), nullable=False)
    cargo_condition = Column(String(255), nullable=False)
    has_discrepancy = Column(Boolean, nullable=False, default=False)
    discrepancy_reason = Column(String(1000), nullable=True)
    notes = Column(String(2000), nullable=True)
    evidence_orig_filename = Column(String(255), nullable=True)
    evidence_stored_filename = Column(String(255), nullable=True)
    evidence_mime_type = Column(String(100), nullable=True)
    evidence_size_bytes = Column(Integer, nullable=True)

    created_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_by_username = Column(String(50), nullable=False)
    confirmed_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    confirmed_by_username = Column(String(50), nullable=True)
    confirmed_at = Column(DateTime, nullable=True)
    cancelled_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    cancelled_by_username = Column(String(50), nullable=True)
    cancelled_at = Column(DateTime, nullable=True)
    cancel_reason = Column(String(500), nullable=True)
    confirm_idempotency_key = Column(String(80), nullable=True, index=True)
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

    warehouse_lot = relationship("WarehouseLot", back_populates="inbound_receipts")
    service_order = relationship("ServiceOrder", foreign_keys=[service_order_id])
    lines = relationship(
        "WarehouseInboundReceiptLine",
        back_populates="inbound_receipt",
        cascade="all, delete-orphan",
        order_by="WarehouseInboundReceiptLine.id.asc()",
    )


class WarehouseInboundReceiptLine(Base):
    """
    SQLAlchemy model for WHS-02 Inbound Receipt line items.
    Canonical constraints cited from specs/028-warehouse-inbound-receipt/data-model.md.
    """

    __tablename__ = "warehouse_inbound_receipt_lines"
    __table_args__ = (
        CheckConstraint("received_quantity > 0", name="ck_whs_inbound_line_qty_pos"),
        UniqueConstraint(
            "inbound_receipt_id",
            "warehouse_lot_line_id",
            name="uq_whs_receipt_lot_line",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    inbound_receipt_id = Column(
        Integer,
        ForeignKey("warehouse_inbound_receipts.id", ondelete="CASCADE"),
        nullable=False,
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
    planned_quantity_snapshot = Column(Integer, nullable=False)
    received_quantity = Column(Integer, nullable=False)
    line_condition = Column(String(255), nullable=True)
    line_notes = Column(String(500), nullable=True)

    inbound_receipt = relationship("WarehouseInboundReceipt", back_populates="lines")
    warehouse_lot_line = relationship("WarehouseLotLine", foreign_keys=[warehouse_lot_line_id])
