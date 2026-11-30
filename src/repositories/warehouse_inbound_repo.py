from datetime import datetime
from typing import Dict, List, Optional
from sqlalchemy import update
from sqlalchemy.orm import Session, joinedload

from src.models.service_order import ServiceOrder, ServiceOrderStatus
from src.models.warehouse_inbound import (
    InboundReceiptStatus,
    WarehouseInboundReceipt,
    WarehouseInboundReceiptLine,
)
from src.models.warehouse_lot import WarehouseLot, WarehouseLotLine, WarehouseLotStatus
from src.models.warehouse_lot_audit import WarehouseLotAuditLog
from src.repositories.base import BaseRepository


class WarehouseInboundRepository(BaseRepository[WarehouseInboundReceipt]):
    """Data access layer for WHS-02 WarehouseInboundReceipt & atomic stock posting."""

    def __init__(self, db: Session):
        super().__init__(WarehouseInboundReceipt, db)

    def _base_detail_query(self):
        return self.db.query(WarehouseInboundReceipt).options(
            joinedload(WarehouseInboundReceipt.warehouse_lot).joinedload(WarehouseLot.customer),
            joinedload(WarehouseInboundReceipt.warehouse_lot).joinedload(WarehouseLot.lines),
            joinedload(WarehouseInboundReceipt.service_order),
            joinedload(WarehouseInboundReceipt.lines).joinedload(
                WarehouseInboundReceiptLine.warehouse_lot_line
            ),
        )

    def exists_receipt_code(self, receipt_code: str) -> bool:
        return (
            self.db.query(WarehouseInboundReceipt.id)
            .filter(WarehouseInboundReceipt.receipt_code == receipt_code.strip().upper())
            .first()
            is not None
        )

    def get_by_receipt_code(self, receipt_code: str) -> Optional[WarehouseInboundReceipt]:
        return (
            self._base_detail_query()
            .filter(WarehouseInboundReceipt.receipt_code == receipt_code.strip().upper())
            .first()
        )

    def get_by_confirm_idempotency_key(
        self, warehouse_lot_id: int, idempotency_key: str
    ) -> Optional[WarehouseInboundReceipt]:
        return (
            self._base_detail_query()
            .filter(
                WarehouseInboundReceipt.warehouse_lot_id == warehouse_lot_id,
                WarehouseInboundReceipt.confirm_idempotency_key == idempotency_key,
            )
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

    def list_by_lot_id(
        self, warehouse_lot_id: int, *, status_filter: Optional[str] = None
    ) -> List[WarehouseInboundReceipt]:
        query = self._base_detail_query().filter(
            WarehouseInboundReceipt.warehouse_lot_id == warehouse_lot_id
        )
        if status_filter and status_filter.strip():
            query = query.filter(
                WarehouseInboundReceipt.status == status_filter.strip().upper()
            )
        return query.order_by(
            WarehouseInboundReceipt.created_at.desc(), WarehouseInboundReceipt.id.desc()
        ).all()

    def replace_receipt_lines(
        self, receipt: WarehouseInboundReceipt, new_lines: List[WarehouseInboundReceiptLine]
    ) -> None:
        receipt.lines.clear()
        self.db.flush()
        for item in new_lines:
            receipt.lines.append(item)

    def update_draft_with_version_lock(
        self, receipt_id: int, expected_version: int, values: Dict[str, object]
    ) -> bool:
        stmt = (
            update(WarehouseInboundReceipt)
            .where(
                WarehouseInboundReceipt.id == receipt_id,
                WarehouseInboundReceipt.status == InboundReceiptStatus.DRAFT.value,
                WarehouseInboundReceipt.version == expected_version,
            )
            .values(**values, version=expected_version + 1)
        )
        res = self.db.execute(stmt)
        return res.rowcount == 1

    def transition_draft_to_posted_with_lock(
        self, receipt_id: int, expected_version: int, values: Dict[str, object]
    ) -> bool:
        stmt = (
            update(WarehouseInboundReceipt)
            .where(
                WarehouseInboundReceipt.id == receipt_id,
                WarehouseInboundReceipt.status == InboundReceiptStatus.DRAFT.value,
                WarehouseInboundReceipt.version == expected_version,
            )
            .values(
                **values,
                status=InboundReceiptStatus.POSTED.value,
                version=expected_version + 1,
            )
        )
        res = self.db.execute(stmt)
        return res.rowcount == 1

    def transition_draft_to_cancelled_with_lock(
        self, receipt_id: int, expected_version: int, values: Dict[str, object]
    ) -> bool:
        stmt = (
            update(WarehouseInboundReceipt)
            .where(
                WarehouseInboundReceipt.id == receipt_id,
                WarehouseInboundReceipt.status == InboundReceiptStatus.DRAFT.value,
                WarehouseInboundReceipt.version == expected_version,
            )
            .values(
                **values,
                status=InboundReceiptStatus.CANCELLED.value,
                version=expected_version + 1,
            )
        )
        res = self.db.execute(stmt)
        return res.rowcount == 1

    def increment_lot_line_stock_atomic(
        self, warehouse_lot_line_id: int, qty_delta: int
    ) -> bool:
        stmt = (
            update(WarehouseLotLine)
            .where(WarehouseLotLine.id == warehouse_lot_line_id)
            .values(
                current_stock_quantity=WarehouseLotLine.current_stock_quantity + qty_delta,
                total_received_quantity=WarehouseLotLine.total_received_quantity + qty_delta,
                has_transactions=True,
            )
        )
        res = self.db.execute(stmt)
        return res.rowcount == 1

    def mark_lot_in_storage_if_waiting(
        self, lot_id: int, now_utc: datetime
    ) -> bool:
        stmt = (
            update(WarehouseLot)
            .where(
                WarehouseLot.id == lot_id,
                WarehouseLot.status == WarehouseLotStatus.WAITING_RECEIPT.value,
            )
            .values(
                status=WarehouseLotStatus.IN_STORAGE.value,
                first_inbound_at=now_utc,
                updated_at=now_utc,
                version=WarehouseLot.version + 1,
            )
        )
        res = self.db.execute(stmt)
        return res.rowcount == 1

    def mark_order_in_progress_if_confirmed(
        self, order_id: Optional[int]
    ) -> bool:
        if order_id is None:
            return False
        stmt = (
            update(ServiceOrder)
            .where(
                ServiceOrder.id == order_id,
                ServiceOrder.status == ServiceOrderStatus.CONFIRMED.value,
            )
            .values(
                status=ServiceOrderStatus.IN_PROGRESS.value,
                operational_status=WarehouseLotStatus.IN_STORAGE.value,
                version=ServiceOrder.version + 1,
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
        """Return count of DRAFT inbound receipts for a lot (WHS-06 readiness guard)."""
        from sqlalchemy import func as sa_func
        val = (
            self.db.query(sa_func.count(WarehouseInboundReceipt.id))
            .filter(
                WarehouseInboundReceipt.warehouse_lot_id == lot_id,
                WarehouseInboundReceipt.status == InboundReceiptStatus.DRAFT.value,
            )
            .scalar()
        )
        return int(val or 0)

    def list_draft_codes_by_lot(self, lot_id: int) -> List[str]:
        """Return receipt_codes of all DRAFT inbound receipts for a lot (WHS-06 blocker detail)."""
        rows = (
            self.db.query(WarehouseInboundReceipt.receipt_code)
            .filter(
                WarehouseInboundReceipt.warehouse_lot_id == lot_id,
                WarehouseInboundReceipt.status == InboundReceiptStatus.DRAFT.value,
            )
            .order_by(WarehouseInboundReceipt.id.asc())
            .all()
        )
        return [r[0] for r in rows]
