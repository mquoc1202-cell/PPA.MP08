from datetime import datetime
from typing import List, Optional, Tuple
from sqlalchemy import func, or_, update
from sqlalchemy.orm import Session, joinedload

from src.models.order_surcharge import ServiceOrderSurcharge, SurchargeStatus
from src.models.service_order import ServiceOrder
from src.repositories.base import BaseRepository


class SurchargeRepository(BaseRepository[ServiceOrderSurcharge]):
    """Data access layer for SAL-08 ServiceOrderSurcharges."""

    def __init__(self, db: Session):
        super().__init__(ServiceOrderSurcharge, db)

    def get_by_code(self, surcharge_code: str) -> Optional[ServiceOrderSurcharge]:
        return (
            self.db.query(ServiceOrderSurcharge)
            .options(joinedload(ServiceOrderSurcharge.service_order))
            .filter(ServiceOrderSurcharge.surcharge_code == surcharge_code.strip().upper())
            .first()
        )

    def exists_code(self, surcharge_code: str) -> bool:
        return (
            self.db.query(ServiceOrderSurcharge.id)
            .filter(ServiceOrderSurcharge.surcharge_code == surcharge_code)
            .first()
            is not None
        )

    def sum_approved_for_order(self, service_order_id: int) -> int:
        val = (
            self.db.query(func.coalesce(func.sum(ServiceOrderSurcharge.amount_vnd), 0))
            .filter(
                ServiceOrderSurcharge.service_order_id == service_order_id,
                ServiceOrderSurcharge.status == SurchargeStatus.APPROVED.value,
            )
            .scalar()
        )
        return int(val or 0)

    def count_pending_for_order(self, service_order_id: int) -> int:
        return int(
            self.db.query(ServiceOrderSurcharge.id)
            .filter(
                ServiceOrderSurcharge.service_order_id == service_order_id,
                ServiceOrderSurcharge.status == SurchargeStatus.PENDING.value,
            )
            .count()
        )

    def list_pending_codes_for_order(self, service_order_id: int) -> List[str]:
        """Return surcharge_codes of all PENDING surcharges for an order (WHS-06 blocker detail)."""
        rows = (
            self.db.query(ServiceOrderSurcharge.surcharge_code)
            .filter(
                ServiceOrderSurcharge.service_order_id == service_order_id,
                ServiceOrderSurcharge.status == SurchargeStatus.PENDING.value,
            )
            .order_by(ServiceOrderSurcharge.id.asc())
            .all()
        )
        return [r[0] for r in rows]

    def review_with_version_lock(
        self,
        *,
        surcharge_id: int,
        expected_version: int,
        decision: str,
        review_notes: Optional[str],
        reviewer_user_id: Optional[int],
        reviewer_username: str,
        reviewed_at: datetime,
    ) -> bool:
        stmt = (
            update(ServiceOrderSurcharge)
            .where(
                ServiceOrderSurcharge.id == surcharge_id,
                ServiceOrderSurcharge.version == expected_version,
                ServiceOrderSurcharge.status == SurchargeStatus.PENDING.value,
            )
            .values(
                status=decision,
                review_notes=review_notes,
                reviewed_by_user_id=reviewer_user_id,
                reviewed_by_username=reviewer_username,
                reviewed_at=reviewed_at,
                version=expected_version + 1,
            )
        )
        result = self.db.execute(stmt)
        return result.rowcount == 1

    def list_paginated(
        self,
        *,
        status: Optional[str] = None,
        service_type: Optional[str] = None,
        allowed_service_types: Optional[List[str]] = None,
        order_code: Optional[str] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 15,
    ) -> Tuple[List[ServiceOrderSurcharge], int]:
        query = (
            self.db.query(ServiceOrderSurcharge)
            .join(ServiceOrder, ServiceOrderSurcharge.service_order_id == ServiceOrder.id)
            .options(joinedload(ServiceOrderSurcharge.service_order))
        )
        if allowed_service_types is not None:
            query = query.filter(ServiceOrderSurcharge.service_type.in_(allowed_service_types))
        if status:
            query = query.filter(ServiceOrderSurcharge.status == status.strip().upper())
        if service_type:
            query = query.filter(ServiceOrderSurcharge.service_type == service_type.strip().upper())
        if order_code:
            query = query.filter(ServiceOrder.order_code == order_code.strip().upper())
        if search:
            term = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    ServiceOrderSurcharge.surcharge_code.ilike(term),
                    ServiceOrder.order_code.ilike(term),
                    ServiceOrderSurcharge.reason.ilike(term),
                    ServiceOrderSurcharge.requested_by_username.ilike(term),
                )
            )
        total = query.count()
        items = (
            query.order_by(ServiceOrderSurcharge.requested_at.desc(), ServiceOrderSurcharge.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return items, total
