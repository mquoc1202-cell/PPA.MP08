from datetime import datetime
from typing import Dict, List, Optional, Tuple
from sqlalchemy import exists, or_
from sqlalchemy.orm import Session, joinedload

from src.models.customer import Customer
from src.models.service_order import ServiceOrder
from src.models.trip import Trip
from src.models.warehouse_lot import WarehouseLot
from src.models.warehouse_adjustment import WarehouseAdjustmentReceipt
from src.models.warehouse_outbound import WarehouseOutboundReceipt


class WarehouseInventoryRepository:
    """Data access layer for WHS-04 multi-criteria inventory & transport coordination lookup."""

    def __init__(self, db: Session):
        self.db = db

    def search_lots(
        self,
        *,
        lot_code: Optional[str] = None,
        customer_query: Optional[str] = None,
        inbound_from_utc: Optional[datetime] = None,
        inbound_to_utc: Optional[datetime] = None,
        status: Optional[str] = None,
        transport_order_code: Optional[str] = None,
        page: int = 1,
        page_size: int = 15,
    ) -> Tuple[List[WarehouseLot], int]:
        query = (
            self.db.query(WarehouseLot)
            .join(Customer, WarehouseLot.customer_id == Customer.id)
            .options(
                joinedload(WarehouseLot.customer),
                joinedload(WarehouseLot.lines),
                joinedload(WarehouseLot.inbound_receipts),
                joinedload(WarehouseLot.outbound_receipts),
            )
        )

        if lot_code:
            query = query.filter(WarehouseLot.lot_code.ilike(f"%{lot_code}%"))

        if customer_query:
            term = f"%{customer_query}%"
            query = query.filter(
                or_(Customer.name.ilike(term), Customer.customer_code.ilike(term))
            )

        if status:
            query = query.filter(WarehouseLot.status == status)

        if inbound_from_utc is not None:
            query = query.filter(
                WarehouseLot.first_inbound_at.isnot(None),
                WarehouseLot.first_inbound_at >= inbound_from_utc,
            )

        if inbound_to_utc is not None:
            query = query.filter(
                WarehouseLot.first_inbound_at.isnot(None),
                WarehouseLot.first_inbound_at <= inbound_to_utc,
            )

        if transport_order_code:
            t_term = f"%{transport_order_code}%"
            transport_exists = exists().where(
                WarehouseOutboundReceipt.warehouse_lot_id == WarehouseLot.id,
                WarehouseOutboundReceipt.linked_transport_order_id.isnot(None),
                or_(
                    WarehouseOutboundReceipt.linked_transport_order_code.ilike(t_term),
                    exists().where(
                        ServiceOrder.id == WarehouseOutboundReceipt.linked_transport_order_id,
                        ServiceOrder.linked_trip_id == Trip.id,
                        Trip.reference_code.ilike(t_term),
                    ),
                ),
            )
            query = query.filter(transport_exists)

        total = query.count()
        offset = max(0, (page - 1) * page_size)
        items = (
            query.order_by(WarehouseLot.created_at.desc(), WarehouseLot.id.desc())
            .offset(offset)
            .limit(page_size)
            .all()
        )
        return items, total

    def get_lot_full_detail(self, lot_code: str) -> Optional[WarehouseLot]:
        return (
            self.db.query(WarehouseLot)
            .options(
                joinedload(WarehouseLot.customer),
                joinedload(WarehouseLot.lines),
                joinedload(WarehouseLot.inbound_receipts),
                joinedload(WarehouseLot.outbound_receipts).joinedload(
                    WarehouseOutboundReceipt.linked_transport_order
                ).joinedload(ServiceOrder.trip),
                joinedload(WarehouseLot.outbound_receipts).joinedload(
                    WarehouseOutboundReceipt.linked_transport_order
                ).joinedload(ServiceOrder.service_request),
                joinedload(WarehouseLot.adjustment_receipts).joinedload(
                    WarehouseAdjustmentReceipt.source_inbound_receipt
                ),
                joinedload(WarehouseLot.adjustment_receipts).joinedload(
                    WarehouseAdjustmentReceipt.source_outbound_receipt
                ),
                joinedload(WarehouseLot.audit_logs),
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

    def get_orders_map_for_lots(self, lot_ids: List[int]) -> Dict[int, ServiceOrder]:
        if not lot_ids:
            return {}
        rows = (
            self.db.query(ServiceOrder)
            .filter(ServiceOrder.linked_warehouse_lot_id.in_(lot_ids))
            .all()
        )
        return {int(row.linked_warehouse_lot_id): row for row in rows if row.linked_warehouse_lot_id}
