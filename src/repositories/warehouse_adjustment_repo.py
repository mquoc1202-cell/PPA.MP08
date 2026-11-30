from typing import Dict, List, Optional, Tuple
from sqlalchemy import func, update
from sqlalchemy.orm import Session, joinedload

from src.models.service_order import ServiceOrder
from src.models.warehouse_adjustment import (
    AdjustmentStatus,
    AdjustmentType,
    WarehouseAdjustmentReceipt,
)
from src.models.warehouse_inbound import (
    InboundReceiptStatus,
    WarehouseInboundReceipt,
    WarehouseInboundReceiptLine,
)
from src.models.warehouse_lot import WarehouseLot, WarehouseLotLine
from src.models.warehouse_lot_audit import WarehouseLotAuditLog
from src.models.warehouse_outbound import (
    OutboundReceiptStatus,
    WarehouseOutboundReceipt,
    WarehouseOutboundReceiptLine,
)
from src.repositories.base import BaseRepository


class WarehouseAdjustmentRepository(BaseRepository[WarehouseAdjustmentReceipt]):
    """
    Data access layer for WHS-05 WarehouseAdjustmentReceipt:
    BR-12 source remaining calculation, WHS-06 pending counts, CAS approval/rejection,
    and atomic non-negative WarehouseLotLine updates.
    """

    def __init__(self, db: Session):
        super().__init__(WarehouseAdjustmentReceipt, db)

    def _base_detail_query(self):
        return self.db.query(WarehouseAdjustmentReceipt).options(
            joinedload(WarehouseAdjustmentReceipt.warehouse_lot).joinedload(WarehouseLot.customer),
            joinedload(WarehouseAdjustmentReceipt.service_order),
            joinedload(WarehouseAdjustmentReceipt.warehouse_lot_line),
            joinedload(WarehouseAdjustmentReceipt.source_inbound_receipt),
            joinedload(WarehouseAdjustmentReceipt.source_inbound_line),
            joinedload(WarehouseAdjustmentReceipt.source_outbound_receipt),
            joinedload(WarehouseAdjustmentReceipt.source_outbound_line),
        )

    def exists_adjustment_code(self, adjustment_code: str) -> bool:
        return (
            self.db.query(WarehouseAdjustmentReceipt.id)
            .filter(
                WarehouseAdjustmentReceipt.adjustment_code
                == adjustment_code.strip().upper()
            )
            .first()
            is not None
        )

    def get_by_adjustment_code(
        self, adjustment_code: str
    ) -> Optional[WarehouseAdjustmentReceipt]:
        return (
            self._base_detail_query()
            .filter(
                WarehouseAdjustmentReceipt.adjustment_code
                == adjustment_code.strip().upper()
            )
            .first()
        )

    def find_by_request_idempotency(
        self, warehouse_lot_id: int, idempotency_key: str
    ) -> Optional[WarehouseAdjustmentReceipt]:
        return (
            self._base_detail_query()
            .filter(
                WarehouseAdjustmentReceipt.warehouse_lot_id == warehouse_lot_id,
                WarehouseAdjustmentReceipt.request_idempotency_key == idempotency_key,
            )
            .first()
        )

    def get_lot_with_sources(self, lot_code: str) -> Optional[WarehouseLot]:
        return (
            self.db.query(WarehouseLot)
            .options(
                joinedload(WarehouseLot.customer),
                joinedload(WarehouseLot.lines),
                joinedload(WarehouseLot.inbound_receipts).joinedload(
                    WarehouseInboundReceipt.lines
                ),
                joinedload(WarehouseLot.outbound_receipts).joinedload(
                    WarehouseOutboundReceipt.lines
                ),
            )
            .filter(WarehouseLot.lot_code == lot_code.strip().upper())
            .first()
        )

    def get_linked_order(self, warehouse_lot_id: int) -> Optional[ServiceOrder]:
        return (
            self.db.query(ServiceOrder)
            .filter(ServiceOrder.linked_warehouse_lot_id == warehouse_lot_id)
            .first()
        )

    def get_inbound_receipt_by_code(
        self, receipt_code: str
    ) -> Optional[WarehouseInboundReceipt]:
        return (
            self.db.query(WarehouseInboundReceipt)
            .options(joinedload(WarehouseInboundReceipt.lines))
            .filter(
                WarehouseInboundReceipt.receipt_code == receipt_code.strip().upper()
            )
            .first()
        )

    def get_outbound_receipt_by_code(
        self, receipt_code: str
    ) -> Optional[WarehouseOutboundReceipt]:
        return (
            self.db.query(WarehouseOutboundReceipt)
            .options(joinedload(WarehouseOutboundReceipt.lines))
            .filter(
                WarehouseOutboundReceipt.receipt_code == receipt_code.strip().upper()
            )
            .first()
        )

    def get_posted_inbound_line_adjusted_qty(self, source_inbound_line_id: int) -> int:
        val = (
            self.db.query(
                func.coalesce(func.sum(WarehouseAdjustmentReceipt.adjustment_quantity), 0)
            )
            .filter(
                WarehouseAdjustmentReceipt.source_inbound_line_id
                == source_inbound_line_id,
                WarehouseAdjustmentReceipt.status == AdjustmentStatus.POSTED.value,
            )
            .scalar()
        )
        return int(val or 0)

    def get_posted_outbound_line_adjusted_qty(self, source_outbound_line_id: int) -> int:
        val = (
            self.db.query(
                func.coalesce(func.sum(WarehouseAdjustmentReceipt.adjustment_quantity), 0)
            )
            .filter(
                WarehouseAdjustmentReceipt.source_outbound_line_id
                == source_outbound_line_id,
                WarehouseAdjustmentReceipt.status == AdjustmentStatus.POSTED.value,
            )
            .scalar()
        )
        return int(val or 0)

    def get_line_adjustment_sums_map(
        self, warehouse_lot_id: int
    ) -> Tuple[Dict[int, Dict[str, int]], Dict[int, Dict[str, int]]]:
        """Return maps of {source_line_id: {'POSTED': int, 'PENDING': int}} for inbound & outbound."""
        rows = (
            self.db.query(
                WarehouseAdjustmentReceipt.adjustment_type,
                WarehouseAdjustmentReceipt.source_inbound_line_id,
                WarehouseAdjustmentReceipt.source_outbound_line_id,
                WarehouseAdjustmentReceipt.status,
                func.coalesce(func.sum(WarehouseAdjustmentReceipt.adjustment_quantity), 0),
            )
            .filter(
                WarehouseAdjustmentReceipt.warehouse_lot_id == warehouse_lot_id,
                WarehouseAdjustmentReceipt.status.in_(
                    [AdjustmentStatus.POSTED.value, AdjustmentStatus.PENDING.value]
                ),
            )
            .group_by(
                WarehouseAdjustmentReceipt.adjustment_type,
                WarehouseAdjustmentReceipt.source_inbound_line_id,
                WarehouseAdjustmentReceipt.source_outbound_line_id,
                WarehouseAdjustmentReceipt.status,
            )
            .all()
        )
        inb_map: Dict[int, Dict[str, int]] = {}
        out_map: Dict[int, Dict[str, int]] = {}
        for adj_type, inb_id, out_id, st, total_qty in rows:
            if adj_type == AdjustmentType.INBOUND_DECREASE.value and inb_id is not None:
                bucket = inb_map.setdefault(int(inb_id), {"POSTED": 0, "PENDING": 0})
                bucket[st] = int(total_qty or 0)
            elif adj_type == AdjustmentType.OUTBOUND_RETURN.value and out_id is not None:
                bucket = out_map.setdefault(int(out_id), {"POSTED": 0, "PENDING": 0})
                bucket[st] = int(total_qty or 0)
        return inb_map, out_map

    def count_pending_adjustments(self, warehouse_lot_id: int) -> int:
        val = (
            self.db.query(func.count(WarehouseAdjustmentReceipt.id))
            .filter(
                WarehouseAdjustmentReceipt.warehouse_lot_id == warehouse_lot_id,
                WarehouseAdjustmentReceipt.status == AdjustmentStatus.PENDING.value,
            )
            .scalar()
        )
        return int(val or 0)

    def list_pending_adjustment_codes(self, warehouse_lot_id: int) -> List[str]:
        """Return adjustment_codes of all PENDING adjustments for a lot (WHS-06 blocker detail)."""
        rows = (
            self.db.query(WarehouseAdjustmentReceipt.adjustment_code)
            .filter(
                WarehouseAdjustmentReceipt.warehouse_lot_id == warehouse_lot_id,
                WarehouseAdjustmentReceipt.status == AdjustmentStatus.PENDING.value,
            )
            .order_by(WarehouseAdjustmentReceipt.id.asc())
            .all()
        )
        return [r[0] for r in rows]

    def list_by_lot_id(
        self, warehouse_lot_id: int, status_filter: Optional[str] = None
    ) -> List[WarehouseAdjustmentReceipt]:
        q = self._base_detail_query().filter(
            WarehouseAdjustmentReceipt.warehouse_lot_id == warehouse_lot_id
        )
        if status_filter:
            q = q.filter(
                WarehouseAdjustmentReceipt.status == status_filter.strip().upper()
            )
        return q.order_by(
            WarehouseAdjustmentReceipt.created_at.desc(),
            WarehouseAdjustmentReceipt.id.desc(),
        ).all()

    def search_adjustments(
        self,
        *,
        lot_code: Optional[str] = None,
        status: Optional[str] = None,
        adjustment_type: Optional[str] = None,
        page: int = 1,
        page_size: int = 15,
    ) -> Tuple[List[WarehouseAdjustmentReceipt], int]:
        q = self._base_detail_query().join(
            WarehouseLot,
            WarehouseAdjustmentReceipt.warehouse_lot_id == WarehouseLot.id,
        )
        if lot_code:
            q = q.filter(func.upper(WarehouseLot.lot_code).contains(lot_code.upper()))
        if status:
            q = q.filter(WarehouseAdjustmentReceipt.status == status.upper())
        if adjustment_type:
            q = q.filter(
                WarehouseAdjustmentReceipt.adjustment_type == adjustment_type.upper()
            )
        total = q.count()
        items = (
            q.order_by(
                WarehouseAdjustmentReceipt.created_at.desc(),
                WarehouseAdjustmentReceipt.id.desc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return items, total

    def update_pending_evidence_with_lock(
        self,
        adjustment_id: int,
        expected_version: int,
        values: Dict,
    ) -> bool:
        stmt = (
            update(WarehouseAdjustmentReceipt)
            .where(
                WarehouseAdjustmentReceipt.id == adjustment_id,
                WarehouseAdjustmentReceipt.status == AdjustmentStatus.PENDING.value,
                WarehouseAdjustmentReceipt.version == expected_version,
            )
            .values(**values, version=expected_version + 1)
        )
        res = self.db.execute(stmt)
        return res.rowcount == 1

    def transition_pending_decision_with_lock(
        self,
        adjustment_id: int,
        expected_version: int,
        target_status: str,
        values: Dict,
    ) -> bool:
        stmt = (
            update(WarehouseAdjustmentReceipt)
            .where(
                WarehouseAdjustmentReceipt.id == adjustment_id,
                WarehouseAdjustmentReceipt.status == AdjustmentStatus.PENDING.value,
                WarehouseAdjustmentReceipt.version == expected_version,
            )
            .values(status=target_status, **values, version=expected_version + 1)
        )
        res = self.db.execute(stmt)
        return res.rowcount == 1

    def apply_inbound_decrease_atomic(
        self, lot_line_id: int, adjustment_quantity: int
    ) -> bool:
        stmt = (
            update(WarehouseLotLine)
            .where(
                WarehouseLotLine.id == lot_line_id,
                WarehouseLotLine.current_stock_quantity >= adjustment_quantity,
                WarehouseLotLine.total_received_quantity >= adjustment_quantity,
            )
            .values(
                current_stock_quantity=WarehouseLotLine.current_stock_quantity
                - adjustment_quantity,
                total_received_quantity=WarehouseLotLine.total_received_quantity
                - adjustment_quantity,
                has_transactions=True,
            )
        )
        res = self.db.execute(stmt)
        return res.rowcount == 1

    def apply_outbound_return_atomic(
        self, lot_line_id: int, adjustment_quantity: int
    ) -> bool:
        stmt = (
            update(WarehouseLotLine)
            .where(
                WarehouseLotLine.id == lot_line_id,
                WarehouseLotLine.total_issued_quantity >= adjustment_quantity,
            )
            .values(
                current_stock_quantity=WarehouseLotLine.current_stock_quantity
                + adjustment_quantity,
                total_issued_quantity=WarehouseLotLine.total_issued_quantity
                - adjustment_quantity,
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
        created_at,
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
