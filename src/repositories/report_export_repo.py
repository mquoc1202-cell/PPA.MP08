from datetime import datetime
from typing import List, Optional, Tuple
from sqlalchemy import or_
from sqlalchemy.orm import Session

from src.models.booking import ResourceBooking, ResourceType
from src.models.customer import Customer
from src.models.report_export_audit import ReportExportAuditLog
from src.models.service_order import ServiceOrder, ServiceOrderStatus
from src.models.truck import Truck
from src.models.warehouse_lot import WarehouseLot, WarehouseLotLine


class ReportExportRepository:
    """Read-only report query repository & BR-17 export audit persistence (ADM-06)."""

    def __init__(self, db: Session):
        self.db = db

    def query_orders(
        self,
        *,
        status: Optional[str] = None,
        search: Optional[str] = None,
        from_utc: Optional[datetime] = None,
        to_utc: Optional[datetime] = None,
    ) -> List[Tuple[ServiceOrder, Optional[str]]]:
        q = self.db.query(ServiceOrder, Customer.name).outerjoin(
            Customer, Customer.id == ServiceOrder.customer_id
        )
        if status:
            q = q.filter(ServiceOrder.status == status.strip().upper())
        if search:
            kw = f"%{search.strip().lower()}%"
            q = q.filter(
                or_(
                    ServiceOrder.order_code.ilike(kw),
                    Customer.name.ilike(kw),
                    ServiceOrder.scope_summary.ilike(kw),
                )
            )
        if from_utc:
            q = q.filter(ServiceOrder.confirmed_at >= from_utc)
        if to_utc:
            q = q.filter(ServiceOrder.confirmed_at <= to_utc)
        return q.order_by(ServiceOrder.confirmed_at.desc(), ServiceOrder.id.desc()).all()

    def query_vehicle_schedule(
        self,
        *,
        status: Optional[str] = None,
        search: Optional[str] = None,
        from_utc: Optional[datetime] = None,
        to_utc: Optional[datetime] = None,
    ) -> List[Tuple[ResourceBooking, Optional[str]]]:
        q = (
            self.db.query(ResourceBooking, Truck.plate_number)
            .outerjoin(Truck, Truck.id == ResourceBooking.resource_id)
            .filter(ResourceBooking.resource_type == ResourceType.TRUCK.value)
        )
        if status:
            q = q.filter(ResourceBooking.status == status.strip().upper())
        if search:
            kw = f"%{search.strip().lower()}%"
            q = q.filter(
                or_(
                    Truck.plate_number.ilike(kw),
                    ResourceBooking.source_reference_code.ilike(kw),
                )
            )
        if from_utc:
            q = q.filter(ResourceBooking.start_time >= from_utc)
        if to_utc:
            q = q.filter(ResourceBooking.end_time <= to_utc)
        return q.order_by(ResourceBooking.start_time.desc(), ResourceBooking.id.desc()).all()

    def query_inventory(
        self,
        *,
        status: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[Tuple[WarehouseLotLine, WarehouseLot, Optional[str]]]:
        q = (
            self.db.query(WarehouseLotLine, WarehouseLot, Customer.name)
            .join(WarehouseLot, WarehouseLot.id == WarehouseLotLine.warehouse_lot_id)
            .outerjoin(Customer, Customer.id == WarehouseLot.customer_id)
        )
        if status:
            q = q.filter(WarehouseLot.status == status.strip().upper())
        if search:
            kw = f"%{search.strip().lower()}%"
            q = q.filter(
                or_(
                    WarehouseLot.lot_code.ilike(kw),
                    WarehouseLotLine.item_code.ilike(kw),
                    WarehouseLotLine.item_description.ilike(kw),
                    Customer.name.ilike(kw),
                )
            )
        return q.order_by(WarehouseLot.lot_code.asc(), WarehouseLotLine.id.asc()).all()

    def query_receivables(
        self,
        *,
        status: Optional[str] = None,
        search: Optional[str] = None,
        from_utc: Optional[datetime] = None,
        to_utc: Optional[datetime] = None,
    ) -> List[Tuple[ServiceOrder, Optional[str]]]:
        q = self.db.query(ServiceOrder, Customer.name).outerjoin(
            Customer, Customer.id == ServiceOrder.customer_id
        )
        if status:
            q = q.filter(ServiceOrder.status == status.strip().upper())
        if search:
            kw = f"%{search.strip().lower()}%"
            q = q.filter(
                or_(
                    ServiceOrder.order_code.ilike(kw),
                    Customer.name.ilike(kw),
                )
            )
        if from_utc:
            q = q.filter(ServiceOrder.confirmed_at >= from_utc)
        if to_utc:
            q = q.filter(ServiceOrder.confirmed_at <= to_utc)
        return q.order_by(ServiceOrder.confirmed_at.desc(), ServiceOrder.id.desc()).all()

    def add_export_audit(
        self,
        *,
        report_type: str,
        export_scope: str,
        filter_summary: str,
        row_count: int,
        actor_user_id: int,
        actor_username: str,
    ) -> ReportExportAuditLog:
        entry = ReportExportAuditLog(
            report_type=report_type,
            export_scope=export_scope,
            filter_summary=filter_summary[:500],
            row_count=row_count,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
        )
        self.db.add(entry)
        self.db.commit()
        self.db.refresh(entry)
        return entry

    def list_recent_exports(self, limit: int = 20) -> List[ReportExportAuditLog]:
        return (
            self.db.query(ReportExportAuditLog)
            .order_by(ReportExportAuditLog.exported_at.desc(), ReportExportAuditLog.id.desc())
            .limit(limit)
            .all()
        )
