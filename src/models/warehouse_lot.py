import enum
from datetime import datetime, timezone
from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from src.core.database import Base


class WarehouseLotStatus(str, enum.Enum):
    WAITING_RECEIPT = "WAITING_RECEIPT"
    IN_STORAGE = "IN_STORAGE"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class WarehouseLot(Base):
    """
    SQLAlchemy Model for initial WAREHOUSE operational lot (SRS 4.2, 5, BR-10, BR-11).
    Canonical constraints cited from data-model.md:
    - WarehouseLot.lot_code: String(30), UNIQUE, NOT NULL (LOT-YYYYMMDD-XXXXXX)
    - WarehouseLot.customer_id: Integer FK -> customers.id (ON DELETE RESTRICT), NOT NULL
    - WarehouseLot.status: String(20), NOT NULL, DEFAULT 'WAITING_RECEIPT',
      CHECK IN ('WAITING_RECEIPT', 'IN_STORAGE', 'COMPLETED', 'CANCELLED')
    - WarehouseLot.cargo_description: String(500), NOT NULL
    - WarehouseLot.expected_inbound_time / expected_outbound_time: DateTime, NOT NULL
    - WarehouseLot.contact_name: String(200), NOT NULL
    - WarehouseLot.contact_phone: String(20), NOT NULL
    - WarehouseLot.created_at / updated_at: DateTime, NOT NULL
    """

    __tablename__ = "warehouse_lots"
    __table_args__ = (
        CheckConstraint(
            "status IN ('WAITING_RECEIPT', 'IN_STORAGE', 'COMPLETED', 'CANCELLED')",
            name="ck_warehouse_lot_status_valid",
        ),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    lot_code = Column(String(30), nullable=False, unique=True, index=True)
    customer_id = Column(
        Integer,
        ForeignKey("customers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status = Column(String(20), nullable=False, default=WarehouseLotStatus.WAITING_RECEIPT.value, index=True)
    cargo_description = Column(String(500), nullable=False)
    expected_inbound_time = Column(DateTime, nullable=False)
    expected_outbound_time = Column(DateTime, nullable=False)
    contact_name = Column(String(200), nullable=False)
    contact_phone = Column(String(20), nullable=False)
    storage_requirements = Column(String(2000), nullable=True)
    handling_notes = Column(String(2000), nullable=True)
    prepared_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    prepared_by_username = Column(String(50), nullable=True)
    prepared_at = Column(DateTime, nullable=True)
    preparation_idempotency_key = Column(String(80), nullable=True, index=True)
    first_inbound_at = Column(DateTime, nullable=True)
    # WHS-06 completion fields
    completed_at = Column(DateTime, nullable=True)
    completed_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    completed_by_username = Column(String(50), nullable=True)
    completion_note = Column(String(1000), nullable=True)
    completion_idempotency_key = Column(String(80), nullable=True, index=True)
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

    customer = relationship("Customer", foreign_keys=[customer_id])
    lines = relationship(
        "WarehouseLotLine",
        back_populates="warehouse_lot",
        cascade="all, delete-orphan",
        order_by="WarehouseLotLine.id.asc()",
    )
    inbound_receipts = relationship(
        "WarehouseInboundReceipt",
        back_populates="warehouse_lot",
        order_by="WarehouseInboundReceipt.created_at.desc(), WarehouseInboundReceipt.id.desc()",
    )
    outbound_receipts = relationship(
        "WarehouseOutboundReceipt",
        back_populates="warehouse_lot",
        order_by="WarehouseOutboundReceipt.created_at.desc(), WarehouseOutboundReceipt.id.desc()",
    )
    adjustment_receipts = relationship(
        "WarehouseAdjustmentReceipt",
        back_populates="warehouse_lot",
        order_by="WarehouseAdjustmentReceipt.created_at.desc(), WarehouseAdjustmentReceipt.id.desc()",
    )
    audit_logs = relationship(
        "WarehouseLotAuditLog",
        back_populates="warehouse_lot",
        cascade="all, delete-orphan",
        order_by="WarehouseLotAuditLog.created_at.desc(), WarehouseLotAuditLog.id.desc()",
    )


class WarehouseLotLine(Base):
    """
    Canonical constraints cited from data-model.md & WHS-01/WHS-02/WHS-03:
    - WarehouseLotLine.warehouse_lot_id: Integer FK -> warehouse_lots.id (ON DELETE CASCADE), INDEX
    - WarehouseLotLine.item_code: String(60), NULLABLE at SQL layer for legacy SAL-06 compatibility
    - WarehouseLotLine.item_description: String(300), NOT NULL
    - WarehouseLotLine.counting_unit: String(30), NOT NULL
    - WarehouseLotLine.planned_quantity: Integer, NOT NULL, CHECK > 0
    - WarehouseLotLine.current_stock_quantity: Integer, NOT NULL, DEFAULT 0, CHECK >= 0
    - WarehouseLotLine.total_received_quantity: Integer, NOT NULL, DEFAULT 0, CHECK >= 0
    - WarehouseLotLine.total_issued_quantity: Integer, NOT NULL, DEFAULT 0, CHECK >= 0
    - WarehouseLotLine.has_transactions: Boolean, NOT NULL, DEFAULT False
    """

    __tablename__ = "warehouse_lot_lines"
    __table_args__ = (
        CheckConstraint("planned_quantity > 0", name="ck_whs_lot_line_planned_pos"),
        CheckConstraint("current_stock_quantity >= 0", name="ck_whs_lot_line_stock_nonneg"),
        CheckConstraint("total_received_quantity >= 0", name="ck_whs_lot_line_total_rec_nonneg"),
        CheckConstraint("total_issued_quantity >= 0", name="ck_whs_lot_line_total_iss_nonneg"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    warehouse_lot_id = Column(
        Integer,
        ForeignKey("warehouse_lots.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    item_code = Column(String(60), nullable=True)
    item_description = Column(String(300), nullable=False)
    counting_unit = Column(String(30), nullable=False)
    planned_quantity = Column(Integer, nullable=False)
    current_stock_quantity = Column(Integer, nullable=False, default=0)
    total_received_quantity = Column(Integer, nullable=False, default=0)
    total_issued_quantity = Column(Integer, nullable=False, default=0)
    has_transactions = Column(Boolean, nullable=False, default=False)

    warehouse_lot = relationship("WarehouseLot", back_populates="lines")
