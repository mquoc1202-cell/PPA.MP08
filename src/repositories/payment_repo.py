from datetime import datetime
from typing import List, Optional

from sqlalchemy import update
from sqlalchemy.orm import Session, joinedload

from src.models.payment_transaction import (
    PaymentMethod,
    PaymentTransaction,
    PaymentTransactionStatus,
    PaymentTransactionType,
)
from src.models.service_order import ServiceOrder, ServiceOrderAuditLog, ServiceOrderStatus
from src.repositories.base import BaseRepository


class PaymentRepository(BaseRepository[PaymentTransaction]):
    """Data access layer for PAY-02 immutable PaymentTransaction ledger and CAS balance updates."""

    def __init__(self, db: Session):
        super().__init__(PaymentTransaction, db)

    def get_order_by_code(self, order_code: str) -> Optional[ServiceOrder]:
        return (
            self.db.query(ServiceOrder)
            .options(
                joinedload(ServiceOrder.customer_snapshot),
                joinedload(ServiceOrder.surcharges),
                joinedload(ServiceOrder.payment_transactions),
                joinedload(ServiceOrder.trip),
                joinedload(ServiceOrder.rental_record),
                joinedload(ServiceOrder.warehouse_lot),
            )
            .filter(ServiceOrder.order_code == order_code.strip().upper())
            .first()
        )

    def list_by_order_id(self, service_order_id: int) -> List[PaymentTransaction]:
        return (
            self.db.query(PaymentTransaction)
            .options(joinedload(PaymentTransaction.service_order))
            .filter(PaymentTransaction.service_order_id == service_order_id)
            .order_by(PaymentTransaction.recorded_at.desc(), PaymentTransaction.id.desc())
            .all()
        )

    def get_by_transaction_code(self, transaction_code: str) -> Optional[PaymentTransaction]:
        return (
            self.db.query(PaymentTransaction)
            .options(joinedload(PaymentTransaction.service_order))
            .filter(PaymentTransaction.transaction_code == transaction_code.strip().upper())
            .first()
        )

    def exists_transaction_code(self, transaction_code: str) -> bool:
        return (
            self.db.query(PaymentTransaction.id)
            .filter(PaymentTransaction.transaction_code == transaction_code.strip().upper())
            .first()
            is not None
        )

    def get_by_idempotency_key(
        self, *, service_order_id: int, idempotency_key: str
    ) -> Optional[PaymentTransaction]:
        return (
            self.db.query(PaymentTransaction)
            .options(joinedload(PaymentTransaction.service_order))
            .filter(
                PaymentTransaction.service_order_id == service_order_id,
                PaymentTransaction.transaction_type == PaymentTransactionType.COLLECTION.value,
                PaymentTransaction.idempotency_key == idempotency_key,
            )
            .first()
        )

    def get_reversal_by_idempotency_key(
        self, *, reversed_transaction_id: int, idempotency_key: str
    ) -> Optional[PaymentTransaction]:
        return (
            self.db.query(PaymentTransaction)
            .options(joinedload(PaymentTransaction.service_order))
            .filter(
                PaymentTransaction.reversed_transaction_id == reversed_transaction_id,
                PaymentTransaction.transaction_type == PaymentTransactionType.REVERSAL.value,
                PaymentTransaction.idempotency_key == idempotency_key,
            )
            .first()
        )

    def find_existing_bank_transfer_reference(
        self, *, service_order_id: int, normalized_reference_key: str
    ) -> Optional[PaymentTransaction]:
        return (
            self.db.query(PaymentTransaction)
            .filter(
                PaymentTransaction.service_order_id == service_order_id,
                PaymentTransaction.transaction_type == PaymentTransactionType.COLLECTION.value,
                PaymentTransaction.payment_method == PaymentMethod.BANK_TRANSFER.value,
                PaymentTransaction.status == PaymentTransactionStatus.POSTED.value,
                PaymentTransaction.normalized_reference_key == normalized_reference_key,
            )
            .first()
        )

    def mark_transaction_reversed_with_lock(
        self,
        *,
        tx_id: int,
        reversed_by_transaction_code: str,
    ) -> bool:
        stmt = (
            update(PaymentTransaction)
            .where(
                PaymentTransaction.id == tx_id,
                PaymentTransaction.transaction_type == PaymentTransactionType.COLLECTION.value,
                PaymentTransaction.status == PaymentTransactionStatus.POSTED.value,
                PaymentTransaction.reversed_by_transaction_code.is_(None),
            )
            .values(
                status=PaymentTransactionStatus.REVERSED.value,
                reversed_by_transaction_code=reversed_by_transaction_code,
            )
        )
        result = self.db.execute(stmt)
        return (result.rowcount or 0) == 1

    def increment_order_collection_with_version_lock(
        self,
        *,
        order_id: int,
        expected_version: int,
        expected_collected_vnd: int,
        delta_vnd: int,
    ) -> bool:
        stmt = (
            update(ServiceOrder)
            .where(
                ServiceOrder.id == order_id,
                ServiceOrder.version == expected_version,
                ServiceOrder.collected_amount_vnd == expected_collected_vnd,
                ServiceOrder.status != ServiceOrderStatus.CANCELLED.value,
            )
            .values(
                collected_amount_vnd=ServiceOrder.collected_amount_vnd + delta_vnd,
                version=ServiceOrder.version + 1,
            )
        )
        result = self.db.execute(stmt)
        return (result.rowcount or 0) == 1

    def decrement_order_collection_with_version_lock(
        self,
        *,
        order_id: int,
        expected_version: int,
        expected_collected_vnd: int,
        delta_vnd: int,
    ) -> bool:
        stmt = (
            update(ServiceOrder)
            .where(
                ServiceOrder.id == order_id,
                ServiceOrder.version == expected_version,
                ServiceOrder.collected_amount_vnd == expected_collected_vnd,
                ServiceOrder.collected_amount_vnd >= delta_vnd,
            )
            .values(
                collected_amount_vnd=ServiceOrder.collected_amount_vnd - delta_vnd,
                version=ServiceOrder.version + 1,
            )
        )
        result = self.db.execute(stmt)
        return (result.rowcount or 0) == 1

    def create_transaction(
        self,
        *,
        transaction_code: str,
        service_order_id: int,
        transaction_type: str,
        status: str,
        amount_vnd: int,
        actual_paid_at: datetime,
        payment_method: str,
        reference_code: Optional[str],
        normalized_reference_key: Optional[str],
        notes: Optional[str],
        evidence_orig_name: Optional[str],
        evidence_stored_name: Optional[str],
        evidence_content_type: Optional[str],
        evidence_size_bytes: Optional[int],
        recorded_by_user_id: Optional[int],
        recorded_by_username: str,
        recorded_at: datetime,
        idempotency_key: Optional[str],
        reversed_transaction_id: Optional[int] = None,
        reversed_transaction_code: Optional[str] = None,
        reversed_by_transaction_code: Optional[str] = None,
        reversal_reason: Optional[str] = None,
    ) -> PaymentTransaction:
        entry = PaymentTransaction(
            transaction_code=transaction_code,
            service_order_id=service_order_id,
            transaction_type=transaction_type,
            status=status,
            amount_vnd=amount_vnd,
            actual_paid_at=actual_paid_at,
            payment_method=payment_method,
            reference_code=reference_code,
            normalized_reference_key=normalized_reference_key,
            notes=notes,
            evidence_orig_name=evidence_orig_name,
            evidence_stored_name=evidence_stored_name,
            evidence_content_type=evidence_content_type,
            evidence_size_bytes=evidence_size_bytes,
            recorded_by_user_id=recorded_by_user_id,
            recorded_by_username=recorded_by_username,
            recorded_at=recorded_at,
            idempotency_key=idempotency_key,
            reversed_transaction_id=reversed_transaction_id,
            reversed_transaction_code=reversed_transaction_code,
            reversed_by_transaction_code=reversed_by_transaction_code,
            reversal_reason=reversal_reason,
            created_at=recorded_at,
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
