from datetime import datetime
from typing import List, Optional, Tuple
from sqlalchemy import or_, update, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from src.models.service_request import RequestLotLine, ServiceRequest
from src.models.trip import Trip
from src.repositories.base import BaseRepository


class ServiceRequestRepository(BaseRepository[ServiceRequest]):
    """Data access layer for public/internal service requests (PUB-02)."""

    def __init__(self, db: Session):
        super().__init__(ServiceRequest, db)

    def get_by_submission_key(self, submission_key: str) -> Optional[ServiceRequest]:
        """Find existing ServiceRequest by idempotency submission_key."""
        return (
            self.db.query(ServiceRequest)
            .options(joinedload(ServiceRequest.lot_lines))
            .filter(ServiceRequest.submission_key == submission_key)
            .first()
        )

    def get_by_request_code(self, request_code: str) -> Optional[ServiceRequest]:
        """Find ServiceRequest by unique public request_code."""
        return (
            self.db.query(ServiceRequest)
            .options(joinedload(ServiceRequest.lot_lines))
            .filter(ServiceRequest.request_code == request_code)
            .first()
        )

    def get_by_request_or_order_code(self, lookup_code: str) -> Optional[Tuple[ServiceRequest, str]]:
        """
        Find ServiceRequest by either request_code or 1-to-1 linked order_code (BR-05).
        Eagerly loads Trip, TripEvent, and TripIssue for public milestone projection.
        Returns (ServiceRequest, matched_by) where matched_by is 'REQUEST_CODE' or 'ORDER_CODE'.
        """
        row = (
            self.db.query(ServiceRequest)
            .options(
                joinedload(ServiceRequest.trip).joinedload(Trip.events),
                joinedload(ServiceRequest.trip).joinedload(Trip.issues),
            )
            .filter(
                or_(
                    ServiceRequest.request_code == lookup_code,
                    ServiceRequest.order_code == lookup_code,
                )
            )
            .first()
        )
        if row is None:
            return None
        matched_by = "ORDER_CODE" if row.order_code == lookup_code else "REQUEST_CODE"
        return row, matched_by

    def count_recent_by_ip(self, client_ip: str, since_utc: datetime) -> int:
        """Count submissions from the same IP since the rate-limit window start."""
        if not client_ip:
            return 0
        return (
            self.db.query(ServiceRequest)
            .filter(
                ServiceRequest.client_ip == client_ip,
                ServiceRequest.created_at >= since_utc,
            )
            .count()
        )

    def create_with_lot_lines(
        self,
        entity: ServiceRequest,
        lot_lines: List[RequestLotLine],
    ) -> Tuple[ServiceRequest, bool]:
        """
        Atomically persist ServiceRequest and its RequestLotLine rows.
        Returns (persisted_entity, created_new). Handles concurrent duplicate
        submission_key race conditions safely via IntegrityError fallback.
        """
        try:
            self.db.add(entity)
            for line in lot_lines:
                entity.lot_lines.append(line)
            self.db.commit()
            self.db.refresh(entity)
            return entity, True
        except IntegrityError:
            self.db.rollback()
            existing = self.get_by_submission_key(entity.submission_key)
            if existing is not None:
                return existing, False
            raise

    def list_inbox_paginated(
        self,
        *,
        source: Optional[str] = None,
        service_type: Optional[str] = None,
        status: Optional[str] = None,
        assigned_user_id: Optional[int] = None,
        unassigned_only: bool = False,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 15,
    ) -> Tuple[List[ServiceRequest], int]:
        """Filterable paginated inbox for SAL/MGR combining WEBSITE & INTERNAL requests (NFR-06)."""
        query = self.db.query(ServiceRequest).options(
            joinedload(ServiceRequest.customer),
            joinedload(ServiceRequest.assigned_user),
        )
        if source:
            query = query.filter(ServiceRequest.source == source)
        if service_type:
            query = query.filter(ServiceRequest.service_type == service_type)
        if status:
            query = query.filter(ServiceRequest.status == status)
        if unassigned_only:
            query = query.filter(ServiceRequest.assigned_user_id.is_(None))
        elif assigned_user_id is not None:
            query = query.filter(ServiceRequest.assigned_user_id == assigned_user_id)
        if search:
            term = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    ServiceRequest.request_code.ilike(term),
                    ServiceRequest.customer_name.ilike(term),
                    ServiceRequest.contact_name.ilike(term),
                    ServiceRequest.phone_normalized.ilike(term),
                )
            )
        total = query.count()
        items = (
            query.order_by(ServiceRequest.created_at.desc(), ServiceRequest.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return items, total

    def get_detail_by_code(self, request_code: str) -> Optional[ServiceRequest]:
        """Load ServiceRequest with lot_lines, customer, assigned_user, clarifications, communications, assignments, and audit_logs."""
        return (
            self.db.query(ServiceRequest)
            .options(
                joinedload(ServiceRequest.lot_lines),
                joinedload(ServiceRequest.customer),
                joinedload(ServiceRequest.assigned_user),
                joinedload(ServiceRequest.clarifications),
                joinedload(ServiceRequest.assignment_logs),
                joinedload(ServiceRequest.communication_logs),
                joinedload(ServiceRequest.audit_logs),
            )
            .filter(ServiceRequest.request_code == request_code)
            .first()
        )

    def update_with_version_lock(
        self,
        service_request_id: int,
        expected_version: int,
        values: dict,
    ) -> bool:
        """Atomically update ServiceRequest when version == expected_version."""
        stmt = (
            update(ServiceRequest)
            .where(ServiceRequest.id == service_request_id, ServiceRequest.version == expected_version)
            .values(**values, version=expected_version + 1)
        )
        result = self.db.execute(stmt)
        return result.rowcount == 1
