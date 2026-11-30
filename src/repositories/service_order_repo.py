from datetime import datetime
from typing import List, Optional, Tuple
from sqlalchemy import or_, update
from sqlalchemy.orm import Session, joinedload

from src.models.order_snapshot import OrderCustomerSnapshot
from src.models.order_surcharge import ServiceOrderSurcharge, SurchargeStatus
from src.models.rental_record import RentalRecord, RentalStatus
from src.models.service_order import (
    ServiceOrder,
    ServiceOrderAuditLog,
    ServiceOrderContactNote,
    ServiceOrderStatus,
)
from src.models.service_request import ServiceRequest, ServiceRequestStatus
from src.models.trip import Trip, TripStatus
from src.models.warehouse_lot import WarehouseLot, WarehouseLotStatus
from src.repositories.base import BaseRepository


class ServiceOrderRepository(BaseRepository[ServiceOrder]):
    """Data access layer for SAL-06 & SAL-07 ServiceOrders, Lines, Operational Records, Contact Notes, and Audits."""

    def __init__(self, db: Session):
        super().__init__(ServiceOrder, db)

    def _base_detail_query(self):
        return self.db.query(ServiceOrder).options(
            joinedload(ServiceOrder.service_request),
            joinedload(ServiceOrder.quote),
            joinedload(ServiceOrder.customer_snapshot),
            joinedload(ServiceOrder.trip).joinedload(Trip.truck),
            joinedload(ServiceOrder.trip).joinedload(Trip.driver),
            joinedload(ServiceOrder.trip).joinedload(Trip.events),
            joinedload(ServiceOrder.trip).joinedload(Trip.issues),
            joinedload(ServiceOrder.rental_record).joinedload(RentalRecord.assigned_truck),
            joinedload(ServiceOrder.warehouse_lot).joinedload(WarehouseLot.lines),
            joinedload(ServiceOrder.lines),
            joinedload(ServiceOrder.contact_history),
            joinedload(ServiceOrder.surcharges),
            joinedload(ServiceOrder.cancellation_requests),
            joinedload(ServiceOrder.audit_logs),
        )

    def get_by_order_code(self, order_code: str) -> Optional[ServiceOrder]:
        return (
            self._base_detail_query()
            .filter(ServiceOrder.order_code == order_code.strip().upper())
            .first()
        )

    def get_by_request_id(self, service_request_id: int) -> Optional[ServiceOrder]:
        return (
            self._base_detail_query()
            .filter(ServiceOrder.service_request_id == service_request_id)
            .first()
        )

    def get_by_quote_id(self, quote_id: int) -> Optional[ServiceOrder]:
        return (
            self._base_detail_query()
            .filter(ServiceOrder.quote_id == quote_id)
            .first()
        )

    def exists_order_code(self, order_code: str) -> bool:
        return (
            self.db.query(ServiceOrder.id).filter(ServiceOrder.order_code == order_code).first()
            is not None
            or self.db.query(OrderCustomerSnapshot.id)
            .filter(OrderCustomerSnapshot.order_code == order_code)
            .first()
            is not None
        )

    def exists_trip_code(self, trip_code: str) -> bool:
        return self.db.query(Trip.id).filter(Trip.reference_code == trip_code).first() is not None

    def exists_rental_code(self, rental_code: str) -> bool:
        return (
            self.db.query(RentalRecord.id).filter(RentalRecord.rental_code == rental_code).first()
            is not None
        )

    def exists_lot_code(self, lot_code: str) -> bool:
        return (
            self.db.query(WarehouseLot.id).filter(WarehouseLot.lot_code == lot_code).first()
            is not None
        )

    def list_matching_for_tracking(
        self,
        *,
        service_type: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[ServiceOrder]:
        query = (
            self.db.query(ServiceOrder)
            .join(ServiceRequest, ServiceOrder.service_request_id == ServiceRequest.id)
            .join(OrderCustomerSnapshot, ServiceOrder.customer_snapshot_id == OrderCustomerSnapshot.id)
            .options(
                joinedload(ServiceOrder.service_request),
                joinedload(ServiceOrder.customer_snapshot),
                joinedload(ServiceOrder.trip).joinedload(Trip.truck),
                joinedload(ServiceOrder.trip).joinedload(Trip.driver),
                joinedload(ServiceOrder.trip).joinedload(Trip.issues),
                joinedload(ServiceOrder.rental_record).joinedload(RentalRecord.assigned_truck),
                joinedload(ServiceOrder.warehouse_lot),
                joinedload(ServiceOrder.surcharges),
            )
        )
        if service_type:
            query = query.filter(ServiceOrder.service_type == service_type.strip().upper())
        if search:
            term = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    ServiceOrder.order_code.ilike(term),
                    ServiceOrder.locked_quote_code.ilike(term),
                    ServiceRequest.request_code.ilike(term),
                    OrderCustomerSnapshot.snapshot_customer_code.ilike(term),
                    OrderCustomerSnapshot.snapshot_customer_name.ilike(term),
                )
            )
        return query.order_by(ServiceOrder.confirmed_at.desc(), ServiceOrder.id.desc()).all()

    def update_contact_with_version_lock(
        self,
        *,
        order_id: int,
        expected_version: int,
        contact_notes: str,
        actor_username: str,
        now_utc: datetime,
    ) -> bool:
        stmt = (
            update(ServiceOrder)
            .where(
                ServiceOrder.id == order_id,
                ServiceOrder.version == expected_version,
            )
            .values(
                contact_notes=contact_notes,
                contact_updated_by_username=actor_username,
                contact_updated_at=now_utc,
                version=expected_version + 1,
            )
        )
        result = self.db.execute(stmt)
        return result.rowcount == 1

    def add_contact_note(
        self,
        *,
        service_order_id: int,
        entry_type: str,
        contact_channel: str,
        content: str,
        reason: Optional[str],
        impact_summary: Optional[str],
        previous_note_snapshot: Optional[str],
        actual_contact_at: datetime,
        actor_user_id: Optional[int],
        actor_username: str,
        created_at: datetime,
    ) -> ServiceOrderContactNote:
        entry = ServiceOrderContactNote(
            service_order_id=service_order_id,
            entry_type=entry_type,
            contact_channel=contact_channel,
            content=content,
            reason=reason,
            impact_summary=impact_summary,
            previous_note_snapshot=previous_note_snapshot,
            actual_contact_at=actual_contact_at,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            created_at=created_at,
        )
        self.db.add(entry)
        return entry

    def get_blocking_surcharge_counts(self, service_order_id: int) -> Tuple[int, int]:
        """Return (pending_count, approved_count) for SAL-09 BR-15/SAL-08 cancellation guardrails."""
        pending = int(
            self.db.query(ServiceOrderSurcharge.id)
            .filter(
                ServiceOrderSurcharge.service_order_id == service_order_id,
                ServiceOrderSurcharge.status == SurchargeStatus.PENDING.value,
            )
            .count()
        )
        approved = int(
            self.db.query(ServiceOrderSurcharge.id)
            .filter(
                ServiceOrderSurcharge.service_order_id == service_order_id,
                ServiceOrderSurcharge.status == SurchargeStatus.APPROVED.value,
            )
            .count()
        )
        return pending, approved

    def update_order_status_and_cancellation(
        self,
        *,
        order_id: int,
        expected_version: int,
        reason: str,
        actor_user_id: Optional[int],
        actor_username: str,
        cancelled_at: datetime,
    ) -> bool:
        """Atomically transition eligible CONFIRMED ServiceOrder to CANCELLED using optimistic lock."""
        stmt = (
            update(ServiceOrder)
            .where(
                ServiceOrder.id == order_id,
                ServiceOrder.version == expected_version,
                ServiceOrder.status == ServiceOrderStatus.CONFIRMED.value,
            )
            .values(
                status=ServiceOrderStatus.CANCELLED.value,
                operational_status="CANCELLED",
                cancelled_by_user_id=actor_user_id,
                cancelled_by_username=actor_username,
                cancelled_at=cancelled_at,
                cancellation_reason=reason,
                version=expected_version + 1,
            )
        )
        result = self.db.execute(stmt)
        return result.rowcount == 1

    def cancel_operational_record_inline(
        self,
        *,
        order: ServiceOrder,
        now_utc: datetime,
    ) -> Optional[Tuple[str, str]]:
        """
        Transition linked pre-execution operational record (Trip/RentalRecord/WarehouseLot) to CANCELLED
        inside caller's transaction. Returns (op_type, reference_code) if transitioned or None.
        """
        if order.linked_trip_id:
            trip = self.db.query(Trip).filter(Trip.id == order.linked_trip_id).first()
            if trip is not None:
                stmt = (
                    update(Trip)
                    .where(
                        Trip.id == trip.id,
                        Trip.status.in_([TripStatus.UNASSIGNED.value, TripStatus.ASSIGNED.value]),
                    )
                    .values(status=TripStatus.CANCELLED.value, updated_at=now_utc)
                )
                if self.db.execute(stmt).rowcount == 1:
                    return ("FREIGHT", trip.reference_code)
            return None

        if order.linked_rental_id:
            rental = (
                self.db.query(RentalRecord).filter(RentalRecord.id == order.linked_rental_id).first()
            )
            if rental is not None:
                stmt = (
                    update(RentalRecord)
                    .where(
                        RentalRecord.id == rental.id,
                        RentalRecord.status.in_(
                            [RentalStatus.UNASSIGNED.value, RentalStatus.RESERVED.value]
                        ),
                    )
                    .values(status=RentalStatus.CANCELLED.value, updated_at=now_utc)
                )
                if self.db.execute(stmt).rowcount == 1:
                    return ("RENTAL", rental.rental_code)
            return None

        if order.linked_warehouse_lot_id:
            lot = (
                self.db.query(WarehouseLot)
                .filter(WarehouseLot.id == order.linked_warehouse_lot_id)
                .first()
            )
            if lot is not None:
                stmt = (
                    update(WarehouseLot)
                    .where(
                        WarehouseLot.id == lot.id,
                        WarehouseLot.status == WarehouseLotStatus.WAITING_RECEIPT.value,
                    )
                    .values(status=WarehouseLotStatus.CANCELLED.value, updated_at=now_utc)
                )
                if self.db.execute(stmt).rowcount == 1:
                    return ("WAREHOUSE", lot.lot_code)
            return None

        return None

    def list_paginated(
        self,
        *,
        service_type: Optional[str] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 15,
    ) -> Tuple[List[ServiceOrder], int]:
        rows = self.list_matching_for_tracking(service_type=service_type, search=search)
        if status:
            st = status.strip().upper()
            rows = [r for r in rows if r.status == st]
        total = len(rows)
        start = (page - 1) * page_size
        return rows[start : start + page_size], total

    def transition_request_confirmed_with_version_lock(
        self,
        *,
        request_id: int,
        expected_version: int,
        order_code: str,
        linked_trip_id: Optional[int],
        now_utc: datetime,
    ) -> bool:
        stmt = (
            update(ServiceRequest)
            .where(
                ServiceRequest.id == request_id,
                ServiceRequest.version == expected_version,
                ServiceRequest.order_code.is_(None),
                ServiceRequest.status.in_(
                    [ServiceRequestStatus.CLARIFYING.value, ServiceRequestStatus.QUOTING.value]
                ),
            )
            .values(
                status=ServiceRequestStatus.CONFIRMED.value,
                order_code=order_code,
                linked_trip_id=linked_trip_id,
                updated_at=now_utc,
                version=expected_version + 1,
            )
        )
        result = self.db.execute(stmt)
        return result.rowcount == 1

    def add_audit_log(
        self,
        *,
        service_order_id: int,
        action: str,
        previous_status: Optional[str],
        new_status: str,
        actor_user_id: Optional[int],
        actor_username: str,
        reason: Optional[str] = None,
        change_summary: Optional[str] = None,
    ) -> ServiceOrderAuditLog:
        entry = ServiceOrderAuditLog(
            service_order_id=service_order_id,
            action=action,
            previous_status=previous_status,
            new_status=new_status,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            reason=reason,
            change_summary=change_summary,
        )
        self.db.add(entry)
        return entry

    def get_blocking_surcharge_counts(self, service_order_id: int) -> Tuple[int, int]:
        """Return (pending_count, approved_count) for SAL-09 BR-15/SAL-08 cancellation guardrails."""
        pending = int(
            self.db.query(ServiceOrderSurcharge.id)
            .filter(
                ServiceOrderSurcharge.service_order_id == service_order_id,
                ServiceOrderSurcharge.status == SurchargeStatus.PENDING.value,
            )
            .count()
        )
        approved = int(
            self.db.query(ServiceOrderSurcharge.id)
            .filter(
                ServiceOrderSurcharge.service_order_id == service_order_id,
                ServiceOrderSurcharge.status == SurchargeStatus.APPROVED.value,
            )
            .count()
        )
        return pending, approved

    def update_order_status_and_cancellation(
        self,
        *,
        order_id: int,
        expected_version: int,
        reason: str,
        actor_user_id: Optional[int],
        actor_username: str,
        cancelled_at: datetime,
    ) -> bool:
        """Atomically transition eligible CONFIRMED ServiceOrder to CANCELLED using optimistic lock."""
        stmt = (
            update(ServiceOrder)
            .where(
                ServiceOrder.id == order_id,
                ServiceOrder.version == expected_version,
                ServiceOrder.status == ServiceOrderStatus.CONFIRMED.value,
            )
            .values(
                status=ServiceOrderStatus.CANCELLED.value,
                operational_status="CANCELLED",
                cancelled_by_user_id=actor_user_id,
                cancelled_by_username=actor_username,
                cancelled_at=cancelled_at,
                cancellation_reason=reason,
                version=expected_version + 1,
            )
        )
        result = self.db.execute(stmt)
        return result.rowcount == 1

    def cancel_operational_record_inline(
        self,
        *,
        order: ServiceOrder,
        now_utc: datetime,
    ) -> Optional[Tuple[str, str]]:
        """
        Transition linked pre-execution operational record (Trip/RentalRecord/WarehouseLot) to CANCELLED
        inside caller's transaction. Returns (op_type, reference_code) if transitioned or None.
        """
        if order.linked_trip_id:
            trip = self.db.query(Trip).filter(Trip.id == order.linked_trip_id).first()
            if trip is not None:
                stmt = (
                    update(Trip)
                    .where(
                        Trip.id == trip.id,
                        Trip.status.in_([TripStatus.UNASSIGNED.value, TripStatus.ASSIGNED.value]),
                    )
                    .values(status=TripStatus.CANCELLED.value, updated_at=now_utc)
                )
                if self.db.execute(stmt).rowcount == 1:
                    return ("FREIGHT", trip.reference_code)
            return None

        if order.linked_rental_id:
            rental = (
                self.db.query(RentalRecord).filter(RentalRecord.id == order.linked_rental_id).first()
            )
            if rental is not None:
                stmt = (
                    update(RentalRecord)
                    .where(
                        RentalRecord.id == rental.id,
                        RentalRecord.status.in_(
                            [RentalStatus.UNASSIGNED.value, RentalStatus.RESERVED.value]
                        ),
                    )
                    .values(status=RentalStatus.CANCELLED.value, updated_at=now_utc)
                )
                if self.db.execute(stmt).rowcount == 1:
                    return ("RENTAL", rental.rental_code)
            return None

        if order.linked_warehouse_lot_id:
            lot = (
                self.db.query(WarehouseLot)
                .filter(WarehouseLot.id == order.linked_warehouse_lot_id)
                .first()
            )
            if lot is not None:
                stmt = (
                    update(WarehouseLot)
                    .where(
                        WarehouseLot.id == lot.id,
                        WarehouseLot.status == WarehouseLotStatus.WAITING_RECEIPT.value,
                    )
                    .values(status=WarehouseLotStatus.CANCELLED.value, updated_at=now_utc)
                )
                if self.db.execute(stmt).rowcount == 1:
                    return ("WAREHOUSE", lot.lot_code)
            return None

        return None
