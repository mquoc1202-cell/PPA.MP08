from datetime import date, datetime
from typing import Dict, List, Optional, Tuple
from sqlalchemy import distinct, func
from sqlalchemy.orm import Session

from src.models.booking import BookingStatus, ResourceBooking, ResourceType
from src.models.driver import Driver, DriverStatus
from src.models.payment_transaction import (
    PaymentTransaction,
    PaymentTransactionStatus,
    PaymentTransactionType,
)
from src.models.rental_record import RentalRecord, RentalStatus
from src.models.service_order import ServiceOrder, ServiceOrderAuditLog, ServiceOrderStatus
from src.models.service_request import ServiceRequest, ServiceRequestStatus
from src.models.trip import Trip, TripStatus
from src.models.truck import Truck, TruckStatus
from src.models.warehouse_lot import WarehouseLot, WarehouseLotLine


class DashboardRepository:
    """Read-only repository computing DISTINCT snapshot & period metrics for ADM-05."""

    def __init__(self, db: Session):
        self.db = db

    def get_requests_snapshot(self) -> Tuple[int, int]:
        new_count = (
            self.db.query(func.count(distinct(ServiceRequest.id)))
            .filter(ServiceRequest.status == ServiceRequestStatus.NEW.value)
            .scalar()
            or 0
        )
        unassigned_count = (
            self.db.query(func.count(distinct(ServiceRequest.id)))
            .filter(
                ServiceRequest.assigned_user_id.is_(None),
                ServiceRequest.status != ServiceRequestStatus.CLOSED_LOST.value,
                ServiceRequest.status != ServiceRequestStatus.CONFIRMED.value,
            )
            .scalar()
            or 0
        )
        return int(new_count), int(unassigned_count)

    def get_requests_period_new(self, from_utc: Optional[datetime], to_utc: Optional[datetime]) -> int:
        q = self.db.query(func.count(distinct(ServiceRequest.id)))
        if from_utc:
            q = q.filter(ServiceRequest.created_at >= from_utc)
        if to_utc:
            q = q.filter(ServiceRequest.created_at <= to_utc)
        return int(q.scalar() or 0)

    def get_orders_snapshot(self) -> Tuple[int, Dict[str, int], Dict[str, int]]:
        by_type_rows = (
            self.db.query(ServiceOrder.service_type, func.count(distinct(ServiceOrder.id)))
            .group_by(ServiceOrder.service_type)
            .all()
        )
        by_status_rows = (
            self.db.query(ServiceOrder.status, func.count(distinct(ServiceOrder.id)))
            .group_by(ServiceOrder.status)
            .all()
        )
        by_type = {k: int(v) for k, v in by_type_rows}
        by_status = {k: int(v) for k, v in by_status_rows}
        total_active = sum(
            v for k, v in by_status.items() if k != ServiceOrderStatus.CANCELLED.value
        )
        return total_active, by_type, by_status

    def get_orders_period_metrics(
        self, from_utc: Optional[datetime], to_utc: Optional[datetime]
    ) -> Tuple[int, int, int]:
        q_conf = self.db.query(func.count(distinct(ServiceOrder.id)))
        if from_utc:
            q_conf = q_conf.filter(ServiceOrder.confirmed_at >= from_utc)
        if to_utc:
            q_conf = q_conf.filter(ServiceOrder.confirmed_at <= to_utc)
        confirmed_count = int(q_conf.scalar() or 0)

        # Completed orders by completion audit timestamp (distinct order IDs)
        q_comp_ids = (
            self.db.query(ServiceOrderAuditLog.service_order_id)
            .filter(ServiceOrderAuditLog.new_status == ServiceOrderStatus.COMPLETED.value)
            .distinct()
        )
        if from_utc:
            q_comp_ids = q_comp_ids.filter(ServiceOrderAuditLog.created_at >= from_utc)
        if to_utc:
            q_comp_ids = q_comp_ids.filter(ServiceOrderAuditLog.created_at <= to_utc)
        comp_ids = [r[0] for r in q_comp_ids.all()]
        if not comp_ids:
            return confirmed_count, 0, 0

        orders = (
            self.db.query(ServiceOrder)
            .filter(
                ServiceOrder.id.in_(comp_ids),
                ServiceOrder.status == ServiceOrderStatus.COMPLETED.value,
            )
            .all()
        )
        completed_value = sum(int(o.locked_amount_vnd or 0) for o in orders)
        return confirmed_count, len(orders), completed_value

    def get_transport_snapshot(self, now_utc: datetime) -> Tuple[int, int]:
        active_statuses = [
            TripStatus.ASSIGNED.value,
            TripStatus.PICKED_UP.value,
            TripStatus.IN_TRANSIT.value,
            TripStatus.DELIVERED.value,
        ]
        in_progress = (
            self.db.query(func.count(distinct(Trip.id)))
            .filter(Trip.status.in_(active_statuses))
            .scalar()
            or 0
        )
        overdue = (
            self.db.query(func.count(distinct(Trip.id)))
            .filter(
                Trip.status.in_(active_statuses),
                Trip.estimated_end_time.isnot(None),
                Trip.estimated_end_time < now_utc,
            )
            .scalar()
            or 0
        )
        return int(in_progress), int(overdue)

    def get_rentals_snapshot(self, now_utc: datetime) -> Tuple[int, int]:
        active_statuses = [
            RentalStatus.RESERVED.value,
            RentalStatus.HANDED_OVER.value,
            RentalStatus.RETURNED.value,
        ]
        in_progress = (
            self.db.query(func.count(distinct(RentalRecord.id)))
            .filter(RentalRecord.status.in_(active_statuses))
            .scalar()
            or 0
        )
        overdue = (
            self.db.query(func.count(distinct(RentalRecord.id)))
            .filter(
                RentalRecord.status.in_(active_statuses),
                RentalRecord.expected_end_time < now_utc,
            )
            .scalar()
            or 0
        )
        return int(in_progress), int(overdue)

    def get_fleet_snapshot(self) -> Dict[str, int]:
        total_trucks = self.db.query(func.count(distinct(Truck.id))).scalar() or 0
        active_trucks = (
            self.db.query(func.count(distinct(Truck.id)))
            .filter(Truck.status == TruckStatus.ACTIVE.value)
            .scalar()
            or 0
        )
        maintenance_trucks = (
            self.db.query(func.count(distinct(Truck.id)))
            .filter(Truck.status == TruckStatus.MAINTENANCE.value)
            .scalar()
            or 0
        )
        inactive_trucks = (
            self.db.query(func.count(distinct(Truck.id)))
            .filter(Truck.status == TruckStatus.INACTIVE.value)
            .scalar()
            or 0
        )
        in_use_trucks = (
            self.db.query(func.count(distinct(ResourceBooking.resource_id)))
            .filter(
                ResourceBooking.resource_type == ResourceType.TRUCK.value,
                ResourceBooking.status.in_(
                    [BookingStatus.CONFIRMED.value, BookingStatus.IN_PROGRESS.value]
                ),
            )
            .scalar()
            or 0
        )
        total_drivers = self.db.query(func.count(distinct(Driver.id))).scalar() or 0
        active_drivers = (
            self.db.query(func.count(distinct(Driver.id)))
            .filter(Driver.status == DriverStatus.ACTIVE.value)
            .scalar()
            or 0
        )
        inactive_drivers = (
            self.db.query(func.count(distinct(Driver.id)))
            .filter(Driver.status == DriverStatus.INACTIVE.value)
            .scalar()
            or 0
        )
        active_bookings = (
            self.db.query(func.count(distinct(ResourceBooking.id)))
            .filter(
                ResourceBooking.status.in_(
                    [BookingStatus.CONFIRMED.value, BookingStatus.IN_PROGRESS.value]
                )
            )
            .scalar()
            or 0
        )
        return {
            "total_trucks": int(total_trucks),
            "active_trucks": int(active_trucks),
            "in_use_trucks": int(in_use_trucks),
            "maintenance_trucks": int(maintenance_trucks),
            "inactive_trucks": int(inactive_trucks),
            "total_drivers": int(total_drivers),
            "active_drivers": int(active_drivers),
            "inactive_drivers": int(inactive_drivers),
            "active_bookings": int(active_bookings),
        }

    def get_recent_trucks_and_drivers(self) -> Tuple[List[Truck], List[Driver]]:
        recent_trucks = self.db.query(Truck).order_by(Truck.id.desc()).limit(5).all()
        recent_drivers = self.db.query(Driver).order_by(Driver.id.desc()).limit(5).all()
        return recent_trucks, recent_drivers

    def get_warehouse_lots_with_stock_count(self) -> int:
        return int(
            self.db.query(func.count(distinct(WarehouseLotLine.warehouse_lot_id)))
            .filter(WarehouseLotLine.current_stock_quantity > 0)
            .scalar()
            or 0
        )

    def get_finance_snapshot(
        self, today_vn: date, from_utc: Optional[datetime], to_utc: Optional[datetime]
    ) -> Tuple[int, int, int]:
        orders = (
            self.db.query(ServiceOrder)
            .filter(ServiceOrder.status != ServiceOrderStatus.CANCELLED.value)
            .all()
        )
        total_receivable = 0
        overdue_count = 0
        for o in orders:
            rem = max(0, int(o.locked_amount_vnd or 0) - int(o.collected_amount_vnd or 0))
            total_receivable += rem
            if rem > 0 and o.payment_due_date and o.payment_due_date < today_vn:
                overdue_count += 1

        q_tx = self.db.query(PaymentTransaction).filter(
            PaymentTransaction.status == PaymentTransactionStatus.POSTED.value
        )
        if from_utc:
            q_tx = q_tx.filter(PaymentTransaction.actual_paid_at >= from_utc)
        if to_utc:
            q_tx = q_tx.filter(PaymentTransaction.actual_paid_at <= to_utc)
        net_collected = 0
        for tx in q_tx.all():
            if tx.transaction_type == PaymentTransactionType.COLLECTION.value:
                net_collected += int(tx.amount_vnd or 0)
            elif tx.transaction_type == PaymentTransactionType.REVERSAL.value:
                net_collected -= int(tx.amount_vnd or 0)

        return total_receivable, overdue_count, net_collected

    # Drill-down queries matching exact counts
    def drilldown_new_requests(self) -> List[ServiceRequest]:
        return (
            self.db.query(ServiceRequest)
            .filter(ServiceRequest.status == ServiceRequestStatus.NEW.value)
            .order_by(ServiceRequest.created_at.desc())
            .all()
        )

    def drilldown_unassigned_requests(self) -> List[ServiceRequest]:
        return (
            self.db.query(ServiceRequest)
            .filter(
                ServiceRequest.assigned_user_id.is_(None),
                ServiceRequest.status != ServiceRequestStatus.CLOSED_LOST.value,
                ServiceRequest.status != ServiceRequestStatus.CONFIRMED.value,
            )
            .order_by(ServiceRequest.created_at.desc())
            .all()
        )

    def drilldown_overdue_trips(self, now_utc: datetime) -> List[Trip]:
        active_statuses = [
            TripStatus.ASSIGNED.value,
            TripStatus.PICKED_UP.value,
            TripStatus.IN_TRANSIT.value,
            TripStatus.DELIVERED.value,
        ]
        return (
            self.db.query(Trip)
            .filter(
                Trip.status.in_(active_statuses),
                Trip.estimated_end_time.isnot(None),
                Trip.estimated_end_time < now_utc,
            )
            .order_by(Trip.estimated_end_time.asc())
            .all()
        )

    def drilldown_overdue_rentals(self, now_utc: datetime) -> List[RentalRecord]:
        active_statuses = [
            RentalStatus.RESERVED.value,
            RentalStatus.HANDED_OVER.value,
            RentalStatus.RETURNED.value,
        ]
        return (
            self.db.query(RentalRecord)
            .filter(
                RentalRecord.status.in_(active_statuses),
                RentalRecord.expected_end_time < now_utc,
            )
            .order_by(RentalRecord.expected_end_time.asc())
            .all()
        )

    def drilldown_lots_with_stock(self) -> List[WarehouseLot]:
        lot_ids = [
            r[0]
            for r in self.db.query(WarehouseLotLine.warehouse_lot_id)
            .filter(WarehouseLotLine.current_stock_quantity > 0)
            .distinct()
            .all()
        ]
        if not lot_ids:
            return []
        return self.db.query(WarehouseLot).filter(WarehouseLot.id.in_(lot_ids)).all()

    def drilldown_overdue_receivables(self, today_vn: date) -> List[ServiceOrder]:
        orders = (
            self.db.query(ServiceOrder)
            .filter(
                ServiceOrder.status != ServiceOrderStatus.CANCELLED.value,
                ServiceOrder.payment_due_date.isnot(None),
                ServiceOrder.payment_due_date < today_vn,
            )
            .order_by(ServiceOrder.payment_due_date.asc())
            .all()
        )
        return [
            o
            for o in orders
            if int(o.locked_amount_vnd or 0) - int(o.collected_amount_vnd or 0) > 0
        ]
