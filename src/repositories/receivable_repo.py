from datetime import date, datetime
from typing import Dict, List, Optional
from sqlalchemy import or_, update
from sqlalchemy.orm import Session, joinedload

from src.models.order_snapshot import OrderCustomerSnapshot
from src.models.payment_due_date_log import PaymentDueDateAuditLog
from src.models.payment_exception import CancellationFinancialException
from src.models.quote import Quote
from src.models.rental_record import RentalRecord
from src.models.service_order import ServiceOrder, ServiceOrderAuditLog, ServiceOrderStatus
from src.models.service_request import ServiceRequest
from src.models.trip import Trip
from src.models.warehouse_lot import WarehouseLot
from src.repositories.base import BaseRepository


class ReceivableRepository(BaseRepository[ServiceOrder]):
    """Data access layer for PAY-01 Receivable Determination & Cancelled Order Financial Exceptions."""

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
            joinedload(ServiceOrder.surcharges),
            joinedload(ServiceOrder.cancellation_requests),
            joinedload(ServiceOrder.financial_exceptions),
            joinedload(ServiceOrder.payment_transactions),
            joinedload(ServiceOrder.due_date_logs),
            joinedload(ServiceOrder.audit_logs),
        )

    def list_receivable_orders(
        self,
        *,
        customer_id: Optional[int] = None,
        service_type: Optional[str] = None,
        due_date_from: Optional[date] = None,
        due_date_to: Optional[date] = None,
        search: Optional[str] = None,
    ) -> List[ServiceOrder]:
        query = (
            self.db.query(ServiceOrder)
            .join(ServiceRequest, ServiceOrder.service_request_id == ServiceRequest.id)
            .join(
                OrderCustomerSnapshot,
                ServiceOrder.customer_snapshot_id == OrderCustomerSnapshot.id,
            )
            .options(
                joinedload(ServiceOrder.service_request),
                joinedload(ServiceOrder.customer_snapshot),
                joinedload(ServiceOrder.trip).joinedload(Trip.truck),
                joinedload(ServiceOrder.trip).joinedload(Trip.driver),
                joinedload(ServiceOrder.trip).joinedload(Trip.issues),
                joinedload(ServiceOrder.rental_record).joinedload(
                    RentalRecord.assigned_truck
                ),
                joinedload(ServiceOrder.warehouse_lot),
                joinedload(ServiceOrder.surcharges),
                joinedload(ServiceOrder.financial_exceptions),
            )
        )
        if customer_id is not None:
            query = query.filter(ServiceOrder.customer_id == int(customer_id))
        if service_type and service_type.strip():
            query = query.filter(
                ServiceOrder.service_type == service_type.strip().upper()
            )
        if due_date_from is not None:
            query = query.filter(ServiceOrder.payment_due_date >= due_date_from)
        if due_date_to is not None:
            query = query.filter(ServiceOrder.payment_due_date <= due_date_to)
        if search and search.strip():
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
        return query.order_by(
            ServiceOrder.confirmed_at.desc(), ServiceOrder.id.desc()
        ).all()

    def get_order_for_receivable(self, order_code: str) -> Optional[ServiceOrder]:
        return (
            self._base_detail_query()
            .filter(ServiceOrder.order_code == order_code.strip().upper())
            .first()
        )

    def list_other_quotes_for_request(
        self, service_request_id: int, locked_quote_code: str
    ) -> List[Quote]:
        return (
            self.db.query(Quote)
            .filter(
                Quote.service_request_id == service_request_id,
                Quote.quote_code != locked_quote_code,
            )
            .order_by(Quote.version_number.desc(), Quote.id.desc())
            .all()
        )

    def exists_exception_code(self, exception_code: str) -> bool:
        return (
            self.db.query(CancellationFinancialException.id)
            .filter(
                CancellationFinancialException.exception_code
                == exception_code.strip().upper()
            )
            .first()
            is not None
        )

    def get_exception_by_idempotency_key(
        self, *, service_order_id: int, idempotency_key: str
    ) -> Optional[CancellationFinancialException]:
        return (
            self.db.query(CancellationFinancialException)
            .filter(
                CancellationFinancialException.service_order_id == service_order_id,
                CancellationFinancialException.idempotency_key == idempotency_key,
            )
            .first()
        )

    def create_exception_record(
        self,
        *,
        exception_code: str,
        service_order_id: int,
        amount_vnd: int,
        status: str,
        reason: str,
        reference_note: Optional[str],
        approved_by_user_id: Optional[int],
        approved_by_username: str,
        approved_at: datetime,
        idempotency_key: Optional[str],
    ) -> CancellationFinancialException:
        entry = CancellationFinancialException(
            exception_code=exception_code,
            service_order_id=service_order_id,
            amount_vnd=amount_vnd,
            status=status,
            reason=reason,
            reference_note=reference_note,
            approved_by_user_id=approved_by_user_id,
            approved_by_username=approved_by_username,
            approved_at=approved_at,
            idempotency_key=idempotency_key,
            created_at=approved_at,
        )
        self.db.add(entry)
        self.db.flush()
        return entry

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

    def list_filter_customers(self) -> List[Dict[str, object]]:
        rows = (
            self.db.query(
                ServiceOrder.customer_id,
                OrderCustomerSnapshot.snapshot_customer_code,
                OrderCustomerSnapshot.snapshot_customer_name,
            )
            .join(
                OrderCustomerSnapshot,
                ServiceOrder.customer_snapshot_id == OrderCustomerSnapshot.id,
            )
            .distinct()
            .order_by(OrderCustomerSnapshot.snapshot_customer_name.asc())
            .all()
        )
        seen: Dict[int, Dict[str, object]] = {}
        for cid, code, name in rows:
            if cid not in seen:
                seen[int(cid)] = {"id": int(cid), "code": code, "name": name}
        return list(seen.values())

    def get_due_date_log_by_idempotency_key(
        self, *, service_order_id: int, idempotency_key: str
    ) -> Optional[PaymentDueDateAuditLog]:
        return (
            self.db.query(PaymentDueDateAuditLog)
            .filter(
                PaymentDueDateAuditLog.service_order_id == service_order_id,
                PaymentDueDateAuditLog.idempotency_key == idempotency_key,
            )
            .first()
        )

    def update_payment_due_date_with_version_lock(
        self,
        *,
        order_id: int,
        expected_version: int,
        new_due_date: date,
    ) -> bool:
        stmt = (
            update(ServiceOrder)
            .where(
                ServiceOrder.id == order_id,
                ServiceOrder.version == expected_version,
                ServiceOrder.status != ServiceOrderStatus.CANCELLED.value,
            )
            .values(
                payment_due_date=new_due_date,
                version=ServiceOrder.version + 1,
            )
        )
        result = self.db.execute(stmt)
        return (result.rowcount or 0) == 1

    def create_due_date_log(
        self,
        *,
        service_order_id: int,
        previous_due_date: date,
        new_due_date: date,
        was_overdue_before: bool,
        remaining_amount_snapshot_vnd: int,
        reason: str,
        updated_by_user_id: Optional[int],
        updated_by_username: str,
        updated_by_role: str,
        idempotency_key: Optional[str],
        created_at: datetime,
    ) -> PaymentDueDateAuditLog:
        entry = PaymentDueDateAuditLog(
            service_order_id=service_order_id,
            previous_due_date=previous_due_date,
            new_due_date=new_due_date,
            was_overdue_before=was_overdue_before,
            remaining_amount_snapshot_vnd=remaining_amount_snapshot_vnd,
            reason=reason,
            updated_by_user_id=updated_by_user_id,
            updated_by_username=updated_by_username,
            updated_by_role=updated_by_role,
            idempotency_key=idempotency_key,
            created_at=created_at,
        )
        self.db.add(entry)
        self.db.flush()
        return entry
