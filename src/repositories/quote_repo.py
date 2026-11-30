from datetime import date, datetime
from typing import List, Optional, Tuple
from sqlalchemy import func, or_, update
from sqlalchemy.orm import Session, joinedload

from src.models.customer import Customer
from src.models.quote import Quote, QuoteLine, QuoteStatus
from src.models.quote_audit import QuoteAuditAction, QuoteAuditLog
from src.models.quote_feedback import QuoteFeedback
from src.models.service_request import ServiceRequest
from src.repositories.base import BaseRepository


class QuoteRepository(BaseRepository[Quote]):
    """Data access layer for SAL-04 & SAL-05 Quotations, QuoteLines, Feedbacks, and Audits."""

    def __init__(self, db: Session):
        super().__init__(Quote, db)

    def get_by_quote_code(self, quote_code: str) -> Optional[Quote]:
        """Load Quote with service_request, customer, parent_quote, feedback, lines, and audit_logs."""
        return (
            self.db.query(Quote)
            .options(
                joinedload(Quote.service_request).joinedload(ServiceRequest.lot_lines),
                joinedload(Quote.customer),
                joinedload(Quote.parent_quote),
                joinedload(Quote.feedback),
                joinedload(Quote.lines),
                joinedload(Quote.audit_logs),
            )
            .filter(Quote.quote_code == quote_code)
            .first()
        )

    def list_by_request_id(self, service_request_id: int) -> List[Quote]:
        """List all quote versions for a ServiceRequest ordered by version_number ASC."""
        return (
            self.db.query(Quote)
            .options(
                joinedload(Quote.service_request),
                joinedload(Quote.customer),
                joinedload(Quote.parent_quote),
                joinedload(Quote.feedback),
            )
            .filter(Quote.service_request_id == service_request_id)
            .order_by(Quote.version_number.asc(), Quote.id.asc())
            .all()
        )

    def get_next_version_number(self, service_request_id: int) -> int:
        max_ver = (
            self.db.query(func.max(Quote.version_number))
            .filter(Quote.service_request_id == service_request_id)
            .scalar()
        )
        return int(max_ver or 0) + 1

    def has_accepted_quote(self, service_request_id: int) -> bool:
        return (
            self.db.query(Quote.id)
            .filter(
                Quote.service_request_id == service_request_id,
                Quote.status == QuoteStatus.ACCEPTED.value,
            )
            .first()
            is not None
        )

    def list_paginated(
        self,
        *,
        request_code: Optional[str] = None,
        service_type: Optional[str] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
        today_hcm: Optional[date] = None,
        page: int = 1,
        page_size: int = 15,
    ) -> Tuple[List[Quote], int]:
        query = (
            self.db.query(Quote)
            .join(ServiceRequest, Quote.service_request_id == ServiceRequest.id)
            .join(Customer, Quote.customer_id == Customer.id)
            .options(
                joinedload(Quote.service_request),
                joinedload(Quote.customer),
                joinedload(Quote.parent_quote),
            )
        )
        if request_code:
            query = query.filter(ServiceRequest.request_code == request_code.strip().upper())
        if service_type:
            query = query.filter(Quote.service_type == service_type.strip().upper())
        if status:
            st = status.strip().upper()
            if st == "EXPIRED" and today_hcm is not None:
                query = query.filter(
                    Quote.status == QuoteStatus.SENT.value,
                    Quote.valid_until < today_hcm,
                )
            elif st == QuoteStatus.SENT.value and today_hcm is not None:
                query = query.filter(
                    Quote.status == QuoteStatus.SENT.value,
                    Quote.valid_until >= today_hcm,
                )
            else:
                query = query.filter(Quote.status == st)
        if search:
            term = f"%{search.strip()}%"
            query = query.filter(
                or_(
                    Quote.quote_code.ilike(term),
                    ServiceRequest.request_code.ilike(term),
                    Customer.customer_code.ilike(term),
                    Customer.name.ilike(term),
                )
            )
        total = query.count()
        items = (
            query.order_by(Quote.created_at.desc(), Quote.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return items, total

    def update_with_version_lock(
        self,
        quote_id: int,
        expected_version: int,
        values: dict,
    ) -> bool:
        stmt = (
            update(Quote)
            .where(
                Quote.id == quote_id,
                Quote.version == expected_version,
                Quote.status == QuoteStatus.DRAFT.value,
            )
            .values(**values, version=expected_version + 1)
        )
        result = self.db.execute(stmt)
        return result.rowcount == 1

    def transition_sent_with_version_lock(
        self,
        quote_id: int,
        expected_version: int,
        values: dict,
    ) -> bool:
        """Atomically transition a SENT quote (to ACCEPTED/REJECTED) if version == expected_version."""
        stmt = (
            update(Quote)
            .where(
                Quote.id == quote_id,
                Quote.version == expected_version,
                Quote.status == QuoteStatus.SENT.value,
            )
            .values(**values, version=expected_version + 1)
        )
        result = self.db.execute(stmt)
        return result.rowcount == 1

    def add_feedback(
        self,
        *,
        quote_id: int,
        outcome: str,
        contact_channel: str,
        actual_feedback_at: datetime,
        feedback_content: Optional[str],
        evidence_original_name: Optional[str],
        evidence_stored_name: Optional[str],
        evidence_content_type: Optional[str],
        evidence_size_bytes: Optional[int],
        recorded_by_user_id: Optional[int],
        recorded_by_username: str,
    ) -> QuoteFeedback:
        row = QuoteFeedback(
            quote_id=quote_id,
            outcome=outcome,
            contact_channel=contact_channel,
            actual_feedback_at=actual_feedback_at,
            feedback_content=feedback_content,
            evidence_original_name=evidence_original_name,
            evidence_stored_name=evidence_stored_name,
            evidence_content_type=evidence_content_type,
            evidence_size_bytes=evidence_size_bytes,
            recorded_by_user_id=recorded_by_user_id,
            recorded_by_username=recorded_by_username,
        )
        self.db.add(row)
        return row

    def supersede_active_sent_quotes(
        self,
        *,
        service_request_id: int,
        exclude_quote_id: int,
        actor_user_id: Optional[int],
        actor_username: str,
        now_utc: datetime,
    ) -> int:
        active_sents = (
            self.db.query(Quote)
            .filter(
                Quote.service_request_id == service_request_id,
                Quote.id != exclude_quote_id,
                Quote.status == QuoteStatus.SENT.value,
            )
            .all()
        )
        count = 0
        for old_q in active_sents:
            old_q.status = QuoteStatus.SUPERSEDED.value
            old_q.updated_at = now_utc
            old_q.version = old_q.version + 1
            self.add_audit_log(
                quote_id=old_q.id,
                action=QuoteAuditAction.SUPERSEDED.value,
                previous_status=QuoteStatus.SENT.value,
                new_status=QuoteStatus.SUPERSEDED.value,
                total_amount_vnd=old_q.total_amount_vnd,
                actor_user_id=actor_user_id,
                actor_username=actor_username,
                change_summary="Bị thay thế bởi phiên bản báo giá SENT mới hơn (BR-04).",
            )
            count += 1
        return count

    def add_audit_log(
        self,
        *,
        quote_id: int,
        action: str,
        previous_status: Optional[str],
        new_status: str,
        total_amount_vnd: int,
        actor_user_id: Optional[int],
        actor_username: str,
        change_summary: Optional[str],
    ) -> QuoteAuditLog:
        row = QuoteAuditLog(
            quote_id=quote_id,
            action=action,
            previous_status=previous_status,
            new_status=new_status,
            total_amount_vnd=total_amount_vnd,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            change_summary=change_summary,
        )
        self.db.add(row)
        return row
