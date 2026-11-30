from datetime import datetime
from typing import Dict, List, Optional
from sqlalchemy import update
from sqlalchemy.orm import Session, joinedload

from src.models.service_order import ServiceOrder, ServiceOrderStatus
from src.models.trip import TripStatus
from src.models.warehouse_lot import WarehouseLot, WarehouseLotLine
from src.models.warehouse_lot_audit import WarehouseLotAuditLog
from src.models.warehouse_outbound import (
    OutboundReceiptStatus,
    WarehouseOutboundReceipt,
    WarehouseOutboundReceiptLine,
)
from src.repositories.base import BaseRepository


class WarehouseOutboundRepository(BaseRepository[WarehouseOutboundReceipt]):
    """Data access layer for WHS-03 WarehouseOutboundReceipt & atomic non-negative stock deduction."""

    def __init__(self, db: Session):
        super().__init__(WarehouseOutboundReceipt, db)

    def _base_detail_query(self):
        return self.db.query(WarehouseOutboundReceipt).options(
            joinedload(WarehouseOutboundReceipt.warehouse_lot).joinedload(WarehouseLot.customer),
            joinedload(WarehouseOutboundReceipt.warehouse_lot).joinedload(WarehouseLot.lines),
            joinedload(WarehouseOutboundReceipt.service_order),
            joinedload(WarehouseOutboundReceipt.linked_transport_order).joinedload(
                ServiceOrder.trip
            ),
            joinedload(WarehouseOutboundReceipt.lines).joinedload(
                WarehouseOutboundReceiptLine.warehouse_lot_line
            ),
        )

    def exists_receipt_code(self, receipt_code: str) -> bool:
        return (
            self.db.query(WarehouseOutboundReceipt.id)
            .filter(WarehouseOutboundReceipt.receipt_code == receipt_code.strip().upper())
            .first()
            is not None
        )

    def get_by_receipt_code(self, receipt_code: str) -> Optional[WarehouseOutboundReceipt]:
        return (
            self._base_detail_query()
            .filter(WarehouseOutboundReceipt.receipt_code == receipt_code.strip().upper())
            .first()
        )

    def get_lot_by_code(self, lot_code: str) -> Optional[WarehouseLot]:
        return (
            self.db.query(WarehouseLot)
            .options(joinedload(WarehouseLot.customer), joinedload(WarehouseLot.lines))
            .filter(WarehouseLot.lot_code == lot_code.strip().upper())
            .first()
        )

    def get_linked_order(self, warehouse_lot_id: int) -> Optional[ServiceOrder]:
        return (
            self.db.query(ServiceOrder)
            .filter(ServiceOrder.linked_warehouse_lot_id == warehouse_lot_id)
            .first()
        )

    def get_transport_order_by_code(self, order_code: str) -> Optional[ServiceOrder]:
        return (
            self.db.query(ServiceOrder)
            .options(joinedload(ServiceOrder.trip), joinedload(ServiceOrder.service_request))
            .filter(ServiceOrder.order_code == order_code.strip().upper())
            .first()
        )

    def list_freight_orders_for_customer(self, customer_id: int) -> List[ServiceOrder]:
        return (
            self.db.query(ServiceOrder)
            .options(joinedload(ServiceOrder.trip), joinedload(ServiceOrder.service_request))
            .filter(
                ServiceOrder.service_type == "FREIGHT",
                ServiceOrder.customer_id == customer_id,
                ServiceOrder.status != ServiceOrderStatus.CANCELLED.value,
            )
            .order_by(ServiceOrder.confirmed_at.desc(), ServiceOrder.id.desc())
            .all()
        )

    def list_by_lot_id(
        self, warehouse_lot_id: int, *, status_filter: Optional[str] = None
    ) -> List[WarehouseOutboundReceipt]:
        query = self._base_detail_query().filter(
            WarehouseOutboundReceipt.warehouse_lot_id == warehouse_lot_id
        )
        if status_filter and status_filter.strip():
            query = query.filter(
                WarehouseOutboundReceipt.status == status_filter.strip().upper()
            )
        return query.order_by(
            WarehouseOutboundReceipt.created_at.desc(), WarehouseOutboundReceipt.id.desc()
        ).all()

    def replace_receipt_lines(
        self,
        receipt: WarehouseOutboundReceipt,
        new_lines: List[WarehouseOutboundReceiptLine],
    ) -> None:
        receipt.lines.clear()
        self.db.flush()
        for item in new_lines:
            receipt.lines.append(item)

    def update_draft_with_version_lock(
        self, receipt_id: int, expected_version: int, values: Dict[str, object]
    ) -> bool:
        stmt = (
            update(WarehouseOutboundReceipt)
            .where(
                WarehouseOutboundReceipt.id == receipt_id,
                WarehouseOutboundReceipt.status == OutboundReceiptStatus.DRAFT.value,
                WarehouseOutboundReceipt.version == expected_version,
            )
            .values(**values, version=expected_version + 1)
        )
        res = self.db.execute(stmt)
        return res.rowcount == 1

    def transition_draft_to_posted_with_lock(
        self, receipt_id: int, expected_version: int, values: Dict[str, object]
    ) -> bool:
        stmt = (
            update(WarehouseOutboundReceipt)
            .where(
                WarehouseOutboundReceipt.id == receipt_id,
                WarehouseOutboundReceipt.status == OutboundReceiptStatus.DRAFT.value,
                WarehouseOutboundReceipt.version == expected_version,
            )
            .values(
                **values,
                status=OutboundReceiptStatus.POSTED.value,
                version=expected_version + 1,
            )
        )
        res = self.db.execute(stmt)
        return res.rowcount == 1

    def transition_draft_to_cancelled_with_lock(
        self, receipt_id: int, expected_version: int, values: Dict[str, object]
    ) -> bool:
        stmt = (
            update(WarehouseOutboundReceipt)
            .where(
                WarehouseOutboundReceipt.id == receipt_id,
                WarehouseOutboundReceipt.status == OutboundReceiptStatus.DRAFT.value,
                WarehouseOutboundReceipt.version == expected_version,
            )
            .values(
                **values,
                status=OutboundReceiptStatus.CANCELLED.value,
                version=expected_version + 1,
            )
        )
        res = self.db.execute(stmt)
        return res.rowcount == 1

    def decrement_lot_line_stock_atomic(
        self,
        *,
        warehouse_lot_line_id: int,
        warehouse_lot_id: int,
        qty_delta: int,
    ) -> bool:
        """Atomic conditional decrement: enforces BR-10 lot ownership and current_stock_quantity >= qty_delta."""
        stmt = (
            update(WarehouseLotLine)
            .where(
                WarehouseLotLine.id == warehouse_lot_line_id,
                WarehouseLotLine.warehouse_lot_id == warehouse_lot_id,
                WarehouseLotLine.current_stock_quantity >= qty_delta,
            )
            .values(
                current_stock_quantity=WarehouseLotLine.current_stock_quantity - qty_delta,
                total_issued_quantity=WarehouseLotLine.total_issued_quantity + qty_delta,
                has_transactions=True,
            )
        )
        res = self.db.execute(stmt)
        return res.rowcount == 1

    def add_audit_log(
        self,
        *,
        warehouse_lot_id: int,
        action: str,
        previous_status: Optional[str],
        new_status: str,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: str,
        change_summary: str,
        created_at: datetime,
    ) -> WarehouseLotAuditLog:
        entry = WarehouseLotAuditLog(
            warehouse_lot_id=warehouse_lot_id,
            action=action,
            previous_status=previous_status,
            new_status=new_status,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            actor_role=actor_role,
            change_summary=change_summary,
            created_at=created_at,
        )
        self.db.add(entry)
        return entry

    # ------------------------------------------------------------------
    # WHS-06 Completion helpers
    # ------------------------------------------------------------------

    def count_draft_by_lot(self, lot_id: int) -> int:
        """Return count of DRAFT outbound receipts for a lot (WHS-06 readiness guard)."""
        from sqlalchemy import func as sa_func
        val = (
            self.db.query(sa_func.count(WarehouseOutboundReceipt.id))
            .filter(
                WarehouseOutboundReceipt.warehouse_lot_id == lot_id,
                WarehouseOutboundReceipt.status == OutboundReceiptStatus.DRAFT.value,
            )
            .scalar()
        )
        return int(val or 0)

    def list_draft_codes_by_lot(self, lot_id: int) -> List[str]:
        """Return receipt_codes of all DRAFT outbound receipts for a lot (WHS-06 blocker detail)."""
        rows = (
            self.db.query(WarehouseOutboundReceipt.receipt_code)
            .filter(
                WarehouseOutboundReceipt.warehouse_lot_id == lot_id,
                WarehouseOutboundReceipt.status == OutboundReceiptStatus.DRAFT.value,
            )
            .order_by(WarehouseOutboundReceipt.id.asc())
            .all()
        )
        return [r[0] for r in rows]
