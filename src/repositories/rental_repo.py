from datetime import datetime
from typing import Dict, List, Optional, Tuple
from sqlalchemy import or_, update
from sqlalchemy.orm import Session, joinedload

from src.models.customer import Customer
from src.models.rental_audit import RentalAuditLog
from src.models.rental_completion_exception import (
    RentalCompletionException,
    RentalCompletionExceptionAuditLog,
)
from src.models.rental_evidence import RentalEvidence
from src.models.rental_handover_note import RentalHandoverNote
from src.models.rental_record import RentalRecord, RentalStatus
from src.models.service_order import ServiceOrder, ServiceOrderStatus
from src.repositories.base import BaseRepository


class RentalRepository(BaseRepository[RentalRecord]):
    """Data access layer for RNT-01 RentalRecords, linked ServiceOrders, and RentalAuditLogs."""

    def __init__(self, db: Session):
        super().__init__(RentalRecord, db)

    def _base_detail_query(self):
        return self.db.query(RentalRecord).options(
            joinedload(RentalRecord.customer),
            joinedload(RentalRecord.assigned_truck),
            joinedload(RentalRecord.audit_logs),
            joinedload(RentalRecord.evidences),
            joinedload(RentalRecord.handover_notes),
            joinedload(RentalRecord.completion_exceptions).joinedload(
                RentalCompletionException.audit_logs
            ),
        )

    def get_by_rental_code(self, rental_code: str) -> Optional[RentalRecord]:
        return (
            self._base_detail_query()
            .filter(RentalRecord.rental_code == rental_code.strip().upper())
            .first()
        )

    def get_linked_order(self, rental_record_id: int) -> Optional[ServiceOrder]:
        return (
            self.db.query(ServiceOrder)
            .filter(ServiceOrder.linked_rental_id == rental_record_id)
            .first()
        )

    def get_orders_map_for_rentals(self, rental_ids: List[int]) -> Dict[int, ServiceOrder]:
        if not rental_ids:
            return {}
        rows = (
            self.db.query(ServiceOrder)
            .filter(ServiceOrder.linked_rental_id.in_(rental_ids))
            .all()
        )
        return {row.linked_rental_id: row for row in rows if row.linked_rental_id is not None}

    def list_paginated(
        self,
        *,
        status: Optional[str] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 15,
    ) -> Tuple[List[RentalRecord], Dict[int, ServiceOrder], int]:
        query = (
            self.db.query(RentalRecord)
            .outerjoin(Customer, RentalRecord.customer_id == Customer.id)
            .outerjoin(ServiceOrder, ServiceOrder.linked_rental_id == RentalRecord.id)
            .options(
                joinedload(RentalRecord.customer),
                joinedload(RentalRecord.assigned_truck),
            )
        )
        if status:
            query = query.filter(RentalRecord.status == status.strip().upper())
        if search:
            term = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    RentalRecord.rental_code.ilike(term),
                    RentalRecord.desired_vehicle_type.ilike(term),
                    Customer.name.ilike(term),
                    Customer.customer_code.ilike(term),
                    ServiceOrder.order_code.ilike(term),
                )
            )
        total = query.count()
        items = (
            query.order_by(RentalRecord.created_at.desc(), RentalRecord.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        orders_map = self.get_orders_map_for_rentals([item.id for item in items])
        return items, orders_map, total

    def reserve_with_version_lock(
        self,
        *,
        rental_id: int,
        expected_version: int,
        truck_id: int,
        start_time: datetime,
        end_time: datetime,
        actor_user_id: Optional[int],
        actor_username: str,
        now_utc: datetime,
    ) -> bool:
        """
        Atomically reserve an UNASSIGNED rental using optimistic lock on version + status.
        Returns True if updated; False if concurrent mutation/status drift occurred.
        """
        stmt = (
            update(RentalRecord)
            .where(
                RentalRecord.id == rental_id,
                RentalRecord.version == expected_version,
                RentalRecord.status == RentalStatus.UNASSIGNED.value,
            )
            .values(
                status=RentalStatus.RESERVED.value,
                assigned_truck_id=truck_id,
                reserved_start_time=start_time,
                reserved_end_time=end_time,
                reserved_by_user_id=actor_user_id,
                reserved_by_username=actor_username,
                reserved_at=now_utc,
                updated_at=now_utc,
                version=expected_version + 1,
            )
        )
        result = self.db.execute(stmt)
        return result.rowcount == 1

    def modify_reservation_with_version_lock(
        self,
        *,
        rental_id: int,
        expected_version: int,
        truck_id: int,
        start_time: datetime,
        end_time: datetime,
        actor_user_id: Optional[int],
        actor_username: str,
        now_utc: datetime,
    ) -> bool:
        """
        Atomically update a RESERVED rental to a replacement truck and/or timeframe
        using optimistic lock on version + status == 'RESERVED'.
        """
        stmt = (
            update(RentalRecord)
            .where(
                RentalRecord.id == rental_id,
                RentalRecord.version == expected_version,
                RentalRecord.status == RentalStatus.RESERVED.value,
            )
            .values(
                assigned_truck_id=truck_id,
                reserved_start_time=start_time,
                reserved_end_time=end_time,
                reserved_by_user_id=actor_user_id,
                reserved_by_username=actor_username,
                reserved_at=now_utc,
                updated_at=now_utc,
                version=expected_version + 1,
            )
        )
        result = self.db.execute(stmt)
        return result.rowcount == 1

    def release_with_version_lock(
        self,
        *,
        rental_id: int,
        expected_version: int,
        now_utc: datetime,
    ) -> bool:
        """
        Atomically transition a RESERVED rental back to UNASSIGNED, clearing reserved vehicle & timestamps.
        """
        stmt = (
            update(RentalRecord)
            .where(
                RentalRecord.id == rental_id,
                RentalRecord.version == expected_version,
                RentalRecord.status == RentalStatus.RESERVED.value,
            )
            .values(
                status=RentalStatus.UNASSIGNED.value,
                assigned_truck_id=None,
                reserved_start_time=None,
                reserved_end_time=None,
                reserved_by_user_id=None,
                reserved_by_username=None,
                reserved_at=None,
                updated_at=now_utc,
                version=expected_version + 1,
            )
        )
        result = self.db.execute(stmt)
        return result.rowcount == 1

    def sync_order_operational_status(
        self,
        *,
        rental_record_id: int,
        operational_status: str,
    ) -> None:
        stmt = (
            update(ServiceOrder)
            .where(ServiceOrder.linked_rental_id == rental_record_id)
            .values(operational_status=operational_status)
        )
        self.db.execute(stmt)

    def add_audit_log(
        self,
        *,
        rental_record_id: int,
        action: str,
        previous_status: Optional[str],
        new_status: str,
        truck_id: Optional[int],
        truck_plate: Optional[str],
        start_time: Optional[datetime],
        end_time: Optional[datetime],
        actor_user_id: Optional[int],
        actor_username: str,
        reason: Optional[str],
        change_summary: str,
        created_at: datetime,
        customer_communication_note: Optional[str] = None,
    ) -> RentalAuditLog:
        entry = RentalAuditLog(
            rental_record_id=rental_record_id,
            action=action,
            previous_status=previous_status,
            new_status=new_status,
            truck_id=truck_id,
            truck_plate=truck_plate,
            start_time=start_time,
            end_time=end_time,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            reason=reason,
            customer_communication_note=customer_communication_note,
            change_summary=change_summary,
            created_at=created_at,
        )
        self.db.add(entry)
        return entry

    def has_active_handover_for_truck(
        self,
        truck_id: int,
        *,
        exclude_rental_id: Optional[int] = None,
    ) -> bool:
        """BR-09 guard: returns True if any other rental holds this truck in HANDED_OVER."""
        query = self.db.query(RentalRecord.id).filter(
            RentalRecord.assigned_truck_id == truck_id,
            RentalRecord.status == RentalStatus.HANDED_OVER.value,
        )
        if exclude_rental_id is not None:
            query = query.filter(RentalRecord.id != exclude_rental_id)
        return query.first() is not None

    def confirm_handover_with_version_lock(
        self,
        *,
        rental_id: int,
        expected_version: int,
        actual_handover_at: datetime,
        handover_recorded_at: datetime,
        handover_by_user_id: Optional[int],
        handover_by_username: str,
        handover_receiver_name: str,
        handover_receiver_phone: Optional[str],
        handover_odometer_km: int,
        handover_body_condition: str,
        handover_fuel_level: str,
        handover_accessories: str,
        handover_idempotency_key: Optional[str],
        identity_verification_required: bool,
        identity_verification_note: Optional[str],
        identity_doc_retention_until: Optional[datetime],
    ) -> bool:
        """
        Atomically transition a RESERVED rental to HANDED_OVER with optimistic version lock.
        Confirmed handover fields become immutable once status leaves RESERVED.
        """
        stmt = (
            update(RentalRecord)
            .where(
                RentalRecord.id == rental_id,
                RentalRecord.version == expected_version,
                RentalRecord.status == RentalStatus.RESERVED.value,
            )
            .values(
                status=RentalStatus.HANDED_OVER.value,
                actual_handover_at=actual_handover_at,
                handover_recorded_at=handover_recorded_at,
                handover_by_user_id=handover_by_user_id,
                handover_by_username=handover_by_username,
                handover_receiver_name=handover_receiver_name,
                handover_receiver_phone=handover_receiver_phone,
                handover_odometer_km=handover_odometer_km,
                handover_body_condition=handover_body_condition,
                handover_fuel_level=handover_fuel_level,
                handover_accessories=handover_accessories,
                handover_idempotency_key=handover_idempotency_key,
                identity_verification_required=identity_verification_required,
                identity_verification_note=identity_verification_note,
                identity_doc_retention_until=identity_doc_retention_until,
                updated_at=handover_recorded_at,
                version=expected_version + 1,
            )
        )
        result = self.db.execute(stmt)
        return result.rowcount == 1

    def sync_order_in_progress_handover(self, *, rental_record_id: int) -> None:
        """Synchronize linked CONFIRMED ServiceOrder to IN_PROGRESS + operational_status HANDED_OVER."""
        stmt = (
            update(ServiceOrder)
            .where(ServiceOrder.linked_rental_id == rental_record_id)
            .values(
                status=ServiceOrderStatus.IN_PROGRESS.value,
                operational_status=RentalStatus.HANDED_OVER.value,
            )
        )
        self.db.execute(stmt)

    def add_evidence(
        self,
        *,
        rental_record_id: int,
        stage: str,
        file_path: str,
        file_name: str,
        file_size_bytes: int,
        mime_type: str,
        is_identity_copy: bool,
        retention_expires_at: Optional[datetime],
        uploaded_by_user_id: Optional[int],
        uploaded_by_username: Optional[str],
        created_at: datetime,
    ) -> RentalEvidence:
        ev = RentalEvidence(
            rental_record_id=rental_record_id,
            stage=stage,
            file_path=file_path,
            file_name=file_name,
            file_size_bytes=file_size_bytes,
            mime_type=mime_type,
            is_identity_copy=is_identity_copy,
            retention_expires_at=retention_expires_at,
            uploaded_by_user_id=uploaded_by_user_id,
            uploaded_by_username=uploaded_by_username,
            created_at=created_at,
        )
        self.db.add(ev)
        return ev

    def get_evidence_by_id(self, evidence_id: int) -> Optional[RentalEvidence]:
        return (
            self.db.query(RentalEvidence)
            .filter(RentalEvidence.id == evidence_id)
            .first()
        )

    def add_handover_note(
        self,
        *,
        rental_record_id: int,
        stage: str,
        note: str,
        author_user_id: Optional[int],
        author_username: str,
        created_at: datetime,
    ) -> RentalHandoverNote:
        entry = RentalHandoverNote(
            rental_record_id=rental_record_id,
            stage=stage,
            note=note,
            author_user_id=author_user_id,
            author_username=author_username,
            created_at=created_at,
        )
        self.db.add(entry)
        return entry

    def confirm_return_with_version_lock(
        self,
        *,
        rental_id: int,
        expected_version: int,
        actual_return_at: datetime,
        return_recorded_at: datetime,
        return_by_user_id: Optional[int],
        return_by_username: str,
        return_person_name: str,
        return_person_phone: Optional[str],
        return_odometer_km: int,
        return_body_condition: str,
        return_fuel_level: str,
        return_accessories: str,
        return_needs_maintenance: bool,
        return_maintenance_note: Optional[str],
        late_minutes: int,
        return_idempotency_key: Optional[str],
    ) -> bool:
        """
        Atomically transition a HANDED_OVER rental to RETURNED without touching handover columns (TPL-RNT-001).
        Requires version == expected_version AND status == 'HANDED_OVER'.
        """
        stmt = (
            update(RentalRecord)
            .where(
                RentalRecord.id == rental_id,
                RentalRecord.version == expected_version,
                RentalRecord.status == RentalStatus.HANDED_OVER.value,
            )
            .values(
                status=RentalStatus.RETURNED.value,
                actual_return_at=actual_return_at,
                return_recorded_at=return_recorded_at,
                return_by_user_id=return_by_user_id,
                return_by_username=return_by_username,
                return_person_name=return_person_name,
                return_person_phone=return_person_phone,
                return_odometer_km=return_odometer_km,
                return_body_condition=return_body_condition,
                return_fuel_level=return_fuel_level,
                return_accessories=return_accessories,
                return_needs_maintenance=return_needs_maintenance,
                return_maintenance_note=return_maintenance_note,
                late_minutes=late_minutes,
                return_idempotency_key=return_idempotency_key,
                updated_at=return_recorded_at,
                version=expected_version + 1,
            )
        )
        result = self.db.execute(stmt)
        return result.rowcount == 1

    def get_order_surcharge_counts(self, service_order_id: int) -> Tuple[int, int]:
        """Return (total_surcharges, pending_surcharges) for a linked ServiceOrder (SAL-08)."""
        from src.models.order_surcharge import ServiceOrderSurcharge, SurchargeStatus

        rows = (
            self.db.query(ServiceOrderSurcharge.status)
            .filter(ServiceOrderSurcharge.service_order_id == service_order_id)
            .all()
        )
        total = len(rows)
        pending = sum(1 for (st,) in rows if st == SurchargeStatus.PENDING.value)
        return total, pending

    def get_order_surcharges(self, service_order_id: int):
        """Return ordered SAL-08 ServiceOrderSurcharge records for a linked ServiceOrder."""
        from src.models.order_surcharge import ServiceOrderSurcharge

        return (
            self.db.query(ServiceOrderSurcharge)
            .filter(ServiceOrderSurcharge.service_order_id == service_order_id)
            .order_by(ServiceOrderSurcharge.requested_at.desc(), ServiceOrderSurcharge.id.desc())
            .all()
        )

    def confirm_completion_with_version_lock(
        self,
        *,
        rental_id: int,
        expected_version: int,
        completed_at: datetime,
        completed_by_user_id: Optional[int],
        completed_by_username: str,
        completion_note: Optional[str],
        completion_idempotency_key: Optional[str],
    ) -> bool:
        """
        Atomically transition a RETURNED rental to COMPLETED without modifying handover/return protocols.
        Requires version == expected_version AND status == 'RETURNED'.
        """
        stmt = (
            update(RentalRecord)
            .where(
                RentalRecord.id == rental_id,
                RentalRecord.version == expected_version,
                RentalRecord.status == RentalStatus.RETURNED.value,
            )
            .values(
                status=RentalStatus.COMPLETED.value,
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

    def sync_order_completed(self, *, rental_record_id: int) -> None:
        """
        Synchronize linked ServiceOrder to COMPLETED + operational_status COMPLETED
        while preserving locked_amount_vnd, collected_amount_vnd, and payment_due_date.
        """
        stmt = (
            update(ServiceOrder)
            .where(ServiceOrder.linked_rental_id == rental_record_id)
            .values(
                status=ServiceOrderStatus.COMPLETED.value,
                operational_status=RentalStatus.COMPLETED.value,
            )
        )
        self.db.execute(stmt)

    def get_exception_by_code(
        self, *, rental_record_id: int, exception_code: str
    ) -> Optional[RentalCompletionException]:
        return (
            self.db.query(RentalCompletionException)
            .filter(
                RentalCompletionException.rental_record_id == rental_record_id,
                RentalCompletionException.exception_code == exception_code.strip().upper(),
            )
            .first()
        )

    def get_exception_by_idempotency_key(
        self, *, rental_record_id: int, idempotency_key: str
    ) -> Optional[RentalCompletionException]:
        return (
            self.db.query(RentalCompletionException)
            .filter(
                RentalCompletionException.rental_record_id == rental_record_id,
                RentalCompletionException.idempotency_key == idempotency_key,
            )
            .first()
        )

    def create_completion_exception(
        self,
        *,
        exception_code: str,
        rental_record_id: int,
        category: str,
        title: str,
        description: str,
        proposed_resolution: str,
        reference_amount_vnd: Optional[int],
        evidence_original_name: Optional[str],
        evidence_stored_name: Optional[str],
        evidence_content_type: Optional[str],
        evidence_size_bytes: Optional[int],
        requested_by_user_id: Optional[int],
        requested_by_username: str,
        requested_by_role: str,
        requested_at: datetime,
        idempotency_key: Optional[str],
    ) -> RentalCompletionException:
        entry = RentalCompletionException(
            exception_code=exception_code,
            rental_record_id=rental_record_id,
            category=category,
            title=title,
            description=description,
            proposed_resolution=proposed_resolution,
            reference_amount_vnd=reference_amount_vnd,
            evidence_original_name=evidence_original_name,
            evidence_stored_name=evidence_stored_name,
            evidence_content_type=evidence_content_type,
            evidence_size_bytes=evidence_size_bytes,
            status="PENDING",
            requested_by_user_id=requested_by_user_id,
            requested_by_username=requested_by_username,
            requested_by_role=requested_by_role,
            requested_at=requested_at,
            idempotency_key=idempotency_key,
            version=1,
        )
        self.db.add(entry)
        self.db.flush()
        return entry

    def review_exception_with_version_lock(
        self,
        *,
        exception_id: int,
        expected_version: int,
        decision: str,
        review_notes: str,
        reviewed_by_user_id: Optional[int],
        reviewed_by_username: str,
        reviewed_at: datetime,
    ) -> bool:
        stmt = (
            update(RentalCompletionException)
            .where(
                RentalCompletionException.id == exception_id,
                RentalCompletionException.version == expected_version,
                RentalCompletionException.status == "PENDING",
            )
            .values(
                status=decision,
                review_notes=review_notes,
                reviewed_by_user_id=reviewed_by_user_id,
                reviewed_by_username=reviewed_by_username,
                reviewed_at=reviewed_at,
                version=expected_version + 1,
            )
        )
        result = self.db.execute(stmt)
        return result.rowcount == 1

    def add_exception_audit_log(
        self,
        *,
        exception_id: int,
        rental_record_id: int,
        action: str,
        previous_status: Optional[str],
        new_status: str,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: str,
        notes: Optional[str],
        created_at: datetime,
    ) -> RentalCompletionExceptionAuditLog:
        entry = RentalCompletionExceptionAuditLog(
            exception_id=exception_id,
            rental_record_id=rental_record_id,
            action=action,
            previous_status=previous_status,
            new_status=new_status,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            actor_role=actor_role,
            notes=notes,
            created_at=created_at,
        )
        self.db.add(entry)
        return entry
