from typing import List, Optional, Tuple
from sqlalchemy import or_, update
from sqlalchemy.orm import Session, joinedload

from src.models.customer import Customer
from src.models.order_snapshot import OrderCustomerSnapshot
from src.repositories.base import BaseRepository


class CustomerRepository(BaseRepository[Customer]):
    """Data access layer for Customer profiles and OrderCustomerSnapshot guards (SAL-01)."""

    def __init__(self, db: Session):
        super().__init__(Customer, db)

    def get_by_id(self, customer_id: int) -> Optional[Customer]:
        return self.db.query(Customer).filter(Customer.id == customer_id).first()

    def get_by_code(self, customer_code: str) -> Optional[Customer]:
        return self.db.query(Customer).filter(Customer.customer_code == customer_code).first()

    def get_detail_with_relations(self, customer_id: int) -> Optional[Customer]:
        """Fetch customer alongside related requests, frozen order snapshots, and audit logs."""
        return (
            self.db.query(Customer)
            .options(
                joinedload(Customer.service_requests),
                joinedload(Customer.order_snapshots),
                joinedload(Customer.audit_logs),
            )
            .filter(Customer.id == customer_id)
            .first()
        )

    def filter_paginated(
        self,
        *,
        status: Optional[str] = None,
        customer_type: Optional[str] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 15,
    ) -> Tuple[List[Customer], int]:
        """Filter customers by status, type, and search across code, name, contact, phone, email."""
        query = self.db.query(Customer)
        if status:
            query = query.filter(Customer.status == status)
        if customer_type:
            query = query.filter(Customer.customer_type == customer_type)
        if search:
            term = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    Customer.customer_code.ilike(term),
                    Customer.name.ilike(term),
                    Customer.contact_name.ilike(term),
                    Customer.phone_normalized.ilike(term),
                    Customer.phone_raw.ilike(term),
                    Customer.email.ilike(term),
                )
            )
        total = query.count()
        items = (
            query.order_by(Customer.updated_at.desc(), Customer.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return items, total

    def find_potential_duplicates(
        self,
        *,
        phone_variants: List[str],
        email_lower: Optional[str],
        exclude_customer_id: Optional[int] = None,
    ) -> List[Customer]:
        """
        Locate existing Customer profiles matching any canonical phone variant or non-empty email.
        Used strictly for duplicate alerting without auto-merging.
        """
        conditions = []
        if phone_variants:
            conditions.append(Customer.phone_normalized.in_(phone_variants))
        if email_lower:
            conditions.append(Customer.email == email_lower)
        if not conditions:
            return []

        query = self.db.query(Customer).filter(or_(*conditions))
        if exclude_customer_id is not None:
            query = query.filter(Customer.id != exclude_customer_id)
        return query.order_by(Customer.id.asc()).all()

    def update_with_version_lock(
        self,
        customer_id: int,
        expected_version: int,
        values: dict,
    ) -> bool:
        """
        Atomically update Customer only when current version == expected_version.
        Returns True if 1 row updated, False on stale-version conflict.
        """
        stmt = (
            update(Customer)
            .where(Customer.id == customer_id, Customer.version == expected_version)
            .values(**values, version=expected_version + 1)
        )
        result = self.db.execute(stmt)
        return result.rowcount == 1

    def get_snapshot_by_order_code(self, order_code: str) -> Optional[OrderCustomerSnapshot]:
        return (
            self.db.query(OrderCustomerSnapshot)
            .filter(OrderCustomerSnapshot.order_code == order_code)
            .first()
        )
