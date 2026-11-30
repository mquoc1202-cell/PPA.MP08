from datetime import datetime
from typing import Dict, List, Optional, Tuple
from sqlalchemy import or_, update
from sqlalchemy.orm import Session, joinedload

from src.models.customer import Customer
from src.models.service_order import ServiceOrder, ServiceOrderAuditLog, ServiceOrderStatus
from src.models.warehouse_adjustment import WarehouseAdjustmentReceipt
from src.models.warehouse_lot import WarehouseLot, WarehouseLotLine, WarehouseLotStatus
from src.models.warehouse_lot_audit import WarehouseLotAuditLog
from src.repositories.base import BaseRepository
from src.repositories.warehouse_adjustment_repo import WarehouseAdjustmentRepository
from src.repositories.warehouse_inbound_repo import WarehouseInboundRepository
from src.repositories.warehouse_outbound_repo import WarehouseOutboundRepository


class WarehouseRepository(BaseRepository[WarehouseLot]):
    """Data access layer for WHS-01..WHS-06 WarehouseLots, Lines, Linked Orders & Audit Trails."""

    def __init__(self, db: Session):
        super().__init__(WarehouseLot, db)

    def _base_detail_query(self):
        return self.db.query(WarehouseLot).options(
            joinedload(WarehouseLot.customer),
            joinedload(WarehouseLot.lines),
            joinedload(WarehouseLot.inbound_receipts),
            joinedload(WarehouseLot.outbound_receipts),
            joinedload(WarehouseLot.adjustment_receipts).joinedload(
                WarehouseAdjustmentReceipt.source_inbound_receipt
            ),
            joinedload(WarehouseLot.adjustment_receipts).joinedload(
                WarehouseAdjustmentReceipt.source_outbound_receipt
            ),
            joinedload(WarehouseLot.audit_logs),
        )

    def exists_lot_code(self, lot_code: str) -> bool:
        return (
            self.db.query(WarehouseLot.id)
            .filter(WarehouseLot.lot_code == lot_code.strip().upper())
            .first()
            is not None
        )

    def get_by_lot_code(self, lot_code: str) -> Optional[WarehouseLot]:
        return (
            self._base_detail_query()
            .filter(WarehouseLot.lot_code == lot_code.strip().upper())
            .first()
        )

    def get_order_by_code(self, order_code: str) -> Optional[ServiceOrder]:
        return (
            self.db.query(ServiceOrder)
            .options(joinedload(ServiceOrder.customer), joinedload(ServiceOrder.warehouse_lot))
            .filter(ServiceOrder.order_code == order_code.strip().upper())
            .first()
        )

    def get_linked_order(self, warehouse_lot_id: int) -> Optional[ServiceOrder]:
        return (
            self.db.query(ServiceOrder)
            .filter(ServiceOrder.linked_warehouse_lot_id == warehouse_lot_id)
            .first()
        )

    def get_orders_map_for_lots(self, lot_ids: List[int]) -> Dict[int, ServiceOrder]:
        if not lot_ids:
            return {}
        rows = (
            self.db.query(ServiceOrder)
            .filter(ServiceOrder.linked_warehouse_lot_id.in_(lot_ids))
            .all()
        )
        return {int(row.linked_warehouse_lot_id): row for row in rows if row.linked_warehouse_lot_id}

    def list_pending_warehouse_orders(
        self,
        *,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 10,
    ) -> Tuple[List[ServiceOrder], int]:
        query = (
            self.db.query(ServiceOrder)
            .join(Customer, ServiceOrder.customer_id == Customer.id)
            .options(joinedload(ServiceOrder.customer), joinedload(ServiceOrder.warehouse_lot))
            .filter(
                ServiceOrder.service_type == "WAREHOUSE",
                ServiceOrder.status.in_([
                    ServiceOrderStatus.CONFIRMED.value,
                    ServiceOrderStatus.IN_PROGRESS.value,
                ]),
            )
        )
        if search and search.strip():
            term = f"%{search.strip()}%"
            query = query.outerjoin(
                WarehouseLot, ServiceOrder.linked_warehouse_lot_id == WarehouseLot.id
            ).filter(
                or_(
                    ServiceOrder.order_code.ilike(term),
                    WarehouseLot.lot_code.ilike(term),
                    Customer.name.ilike(term),
                    Customer.customer_code.ilike(term),
                )
            )
        total = query.count()
        offset = max(0, (page - 1) * page_size)
        items = (
            query.order_by(ServiceOrder.confirmed_at.desc(), ServiceOrder.id.desc())
            .offset(offset)
            .limit(page_size)
            .all()
        )
        return items, total

    def list_paginated_lots(
        self,
        *,
        status: Optional[str] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 15,
    ) -> Tuple[List[WarehouseLot], int]:
        query = (
            self.db.query(WarehouseLot)
            .join(Customer, WarehouseLot.customer_id == Customer.id)
            .outerjoin(ServiceOrder, ServiceOrder.linked_warehouse_lot_id == WarehouseLot.id)
        )
        if status and status.strip():
            query = query.filter(WarehouseLot.status == status.strip().upper())
        if search and search.strip():
            term = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    WarehouseLot.lot_code.ilike(term),
                    WarehouseLot.cargo_description.ilike(term),
                    Customer.name.ilike(term),
                    Customer.customer_code.ilike(term),
                    ServiceOrder.order_code.ilike(term),
                )
            )
        total = query.count()
        offset = max(0, (page - 1) * page_size)
        lot_ids = [
            row[0]
            for row in query.with_entities(WarehouseLot.id)
            .order_by(WarehouseLot.created_at.desc(), WarehouseLot.id.desc())
            .offset(offset)
            .limit(page_size)
            .all()
        ]
        if not lot_ids:
            return [], total
        items = (
            self._base_detail_query()
            .filter(WarehouseLot.id.in_(lot_ids))
            .order_by(WarehouseLot.created_at.desc(), WarehouseLot.id.desc())
            .all()
        )
        return items, total

    def link_order_to_lot_inline(self, *, order_id: int, lot_id: int) -> bool:
        stmt = (
            update(ServiceOrder)
            .where(
                ServiceOrder.id == order_id,
                ServiceOrder.linked_warehouse_lot_id.is_(None),
            )
            .values(
                linked_warehouse_lot_id=lot_id,
                operational_status=WarehouseLotStatus.WAITING_RECEIPT.value,
            )
        )
        result = self.db.execute(stmt)
        return result.rowcount == 1

    def update_lot_with_version_lock(
        self,
        *,
        lot_id: int,
        expected_version: int,
        values: dict,
    ) -> bool:
        payload = dict(values)
        payload["version"] = expected_version + 1
        stmt = (
            update(WarehouseLot)
            .where(
                WarehouseLot.id == lot_id,
                WarehouseLot.version == expected_version,
                WarehouseLot.status.notin_([
                    WarehouseLotStatus.COMPLETED.value,
                    WarehouseLotStatus.CANCELLED.value,
                ]),
            )
            .values(**payload)
        )
        result = self.db.execute(stmt)
        return result.rowcount == 1

    def get_line_by_id(self, line_id: int) -> Optional[WarehouseLotLine]:
        return (
            self.db.query(WarehouseLotLine)
            .filter(WarehouseLotLine.id == line_id)
            .first()
        )

    def add_lot_line(
        self,
        *,
        warehouse_lot_id: int,
        item_code: str,
        item_description: str,
        counting_unit: str,
        planned_quantity: int,
    ) -> WarehouseLotLine:
        line = WarehouseLotLine(
            warehouse_lot_id=warehouse_lot_id,
            item_code=item_code,
            item_description=item_description,
            counting_unit=counting_unit,
            planned_quantity=planned_quantity,
            current_stock_quantity=0,
            has_transactions=False,
        )
        self.db.add(line)
        self.db.flush()
        return line

    def replace_untransacted_lines(
        self,
        *,
        lot: WarehouseLot,
        line_inputs: List[dict],
    ) -> None:
        self.db.query(WarehouseLotLine).filter(
            WarehouseLotLine.warehouse_lot_id == lot.id,
            WarehouseLotLine.has_transactions.is_(False),
        ).delete()
        self.db.flush()
        for item in line_inputs:
            self.db.add(
                WarehouseLotLine(
                    warehouse_lot_id=lot.id,
                    item_code=item["item_code"],
                    item_description=item["item_description"],
                    counting_unit=item["counting_unit"],
                    planned_quantity=item["planned_quantity"],
                    current_stock_quantity=0,
                    has_transactions=False,
                )
            )
        self.db.flush()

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
    # WHS-06 Lot Completion repository helpers
    # ------------------------------------------------------------------

    def get_lot_by_idempotency_key(
        self, completion_idempotency_key: str
    ) -> Optional[WarehouseLot]:
        """Lookup WarehouseLot by completion_idempotency_key for safe replay (NFR-05)."""
        return (
            self._base_detail_query()
            .filter(WarehouseLot.completion_idempotency_key == completion_idempotency_key)
            .first()
        )

    def get_completion_readiness_data(self, lot_id: int) -> dict:
        """
        Aggregate WHS-06 readiness blockers for a WarehouseLot:
        - lines with current_stock_quantity > 0
        - DRAFT inbound receipt codes
        - DRAFT outbound receipt codes
        - PENDING adjustment codes
        """
        lines_with_stock = (
            self.db.query(WarehouseLotLine)
            .filter(
                WarehouseLotLine.warehouse_lot_id == lot_id,
                WarehouseLotLine.current_stock_quantity > 0,
            )
            .order_by(WarehouseLotLine.id.asc())
            .all()
        )
        inbound_repo = WarehouseInboundRepository(self.db)
        outbound_repo = WarehouseOutboundRepository(self.db)
        adj_repo = WarehouseAdjustmentRepository(self.db)
        return {
            "lines_with_stock": lines_with_stock,
            "open_draft_inbound_codes": inbound_repo.list_draft_codes_by_lot(lot_id),
            "open_draft_outbound_codes": outbound_repo.list_draft_codes_by_lot(lot_id),
            "pending_adjustment_codes": adj_repo.list_pending_adjustment_codes(lot_id),
        }

    def confirm_completion_with_version_lock(
        self,
        *,
        lot_id: int,
        expected_version: int,
        completed_at: datetime,
        completed_by_user_id: Optional[int],
        completed_by_username: str,
        completion_note: Optional[str],
        completion_idempotency_key: Optional[str],
    ) -> bool:
        """
        CAS atomic transition IN_STORAGE -> COMPLETED guarded by expected_version (NFR-05).
        Returns True if exactly one row was updated, False on version or status mismatch.
        """
        stmt = (
            update(WarehouseLot)
            .where(
                WarehouseLot.id == lot_id,
                WarehouseLot.version == expected_version,
                WarehouseLot.status == WarehouseLotStatus.IN_STORAGE.value,
            )
            .values(
                status=WarehouseLotStatus.COMPLETED.value,
                completed_at=completed_at,
                completed_by_user_id=completed_by_user_id,
                completed_by_username=completed_by_username,
                completion_note=completion_note,
                completion_idempotency_key=completion_idempotency_key,
                updated_at=completed_at,
                version=expected_version + 1,
            )
        )
        result = self.db.execute(stmt)
        return result.rowcount == 1

    def sync_order_completed_warehouse(self, *, service_order_id: int) -> bool:
        """
        Synchronize linked ServiceOrder from IN_PROGRESS to COMPLETED (BR-06 / WHS-06)
        without modifying locked_amount_vnd, collected_amount_vnd, payment_status, or payment_due_date.
        """
        stmt = (
            update(ServiceOrder)
            .where(
                ServiceOrder.id == service_order_id,
                ServiceOrder.status == ServiceOrderStatus.IN_PROGRESS.value,
            )
            .values(
                status=ServiceOrderStatus.COMPLETED.value,
                operational_status=WarehouseLotStatus.COMPLETED.value,
            )
        )
        result = self.db.execute(stmt)
        return result.rowcount == 1

    def add_service_order_audit_log(
        self,
        *,
        service_order_id: int,
        action: str,
        previous_status: Optional[str],
        new_status: str,
        actor_user_id: Optional[int],
        actor_username: str,
        reason: Optional[str],
        change_summary: str,
        created_at: datetime,
    ) -> ServiceOrderAuditLog:
        """Record an immutable BR-17 ServiceOrderAuditLog entry for WHS-06 completion."""
        entry = ServiceOrderAuditLog(
            service_order_id=service_order_id,
            action=action,
            previous_status=previous_status,
            new_status=new_status,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            reason=reason,
            change_summary=change_summary,
            created_at=created_at,
        )
        self.db.add(entry)
        return entry
