from datetime import datetime
from typing import List, Optional
from sqlalchemy import update
from sqlalchemy.orm import Session, joinedload

from src.models.booking import BookingStatus, ResourceBooking
from src.models.order_cancellation import (
    OrderCancellationRequestStatus,
    ServiceOrderCancellationRequest,
)
from src.models.service_order import ServiceOrder
from src.repositories.base import BaseRepository


class OrderCancellationRepository(BaseRepository[ServiceOrderCancellationRequest]):
    """Data access layer for SAL-09 ServiceOrderCancellationRequests and inline ResourceBooking release."""

    def __init__(self, db: Session):
        super().__init__(ServiceOrderCancellationRequest, db)

    def get_by_code(self, cancellation_code: str) -> Optional[ServiceOrderCancellationRequest]:
        return (
            self.db.query(ServiceOrderCancellationRequest)
            .options(joinedload(ServiceOrderCancellationRequest.service_order))
            .filter(
                ServiceOrderCancellationRequest.cancellation_code
                == cancellation_code.strip().upper()
            )
            .first()
        )

    def exists_code(self, cancellation_code: str) -> bool:
        return (
            self.db.query(ServiceOrderCancellationRequest.id)
            .filter(ServiceOrderCancellationRequest.cancellation_code == cancellation_code)
            .first()
            is not None
        )

    def list_for_order(self, service_order_id: int) -> List[ServiceOrderCancellationRequest]:
        return (
            self.db.query(ServiceOrderCancellationRequest)
            .filter(ServiceOrderCancellationRequest.service_order_id == service_order_id)
            .order_by(
                ServiceOrderCancellationRequest.requested_at.desc(),
                ServiceOrderCancellationRequest.id.desc(),
            )
            .all()
        )

    def list_pending_for_order(
        self, service_order_id: int
    ) -> List[ServiceOrderCancellationRequest]:
        return (
            self.db.query(ServiceOrderCancellationRequest)
            .filter(
                ServiceOrderCancellationRequest.service_order_id == service_order_id,
                ServiceOrderCancellationRequest.status
                == OrderCancellationRequestStatus.PENDING_REVIEW.value,
            )
            .order_by(ServiceOrderCancellationRequest.id.asc())
            .all()
        )

    def mark_pending_executed(
        self,
        *,
        service_order_id: int,
        reviewer_user_id: Optional[int],
        reviewer_username: str,
        review_notes: Optional[str],
        reviewed_at: datetime,
    ) -> int:
        stmt = (
            update(ServiceOrderCancellationRequest)
            .where(
                ServiceOrderCancellationRequest.service_order_id == service_order_id,
                ServiceOrderCancellationRequest.status
                == OrderCancellationRequestStatus.PENDING_REVIEW.value,
            )
            .values(
                status=OrderCancellationRequestStatus.EXECUTED.value,
                reviewed_by_user_id=reviewer_user_id,
                reviewed_by_username=reviewer_username,
                review_notes=review_notes,
                reviewed_at=reviewed_at,
                version=ServiceOrderCancellationRequest.version + 1,
            )
        )
        result = self.db.execute(stmt)
        return int(result.rowcount or 0)

    def reject_with_version_lock(
        self,
        *,
        cancellation_id: int,
        expected_version: int,
        reviewer_user_id: Optional[int],
        reviewer_username: str,
        review_notes: str,
        reviewed_at: datetime,
    ) -> bool:
        stmt = (
            update(ServiceOrderCancellationRequest)
            .where(
                ServiceOrderCancellationRequest.id == cancellation_id,
                ServiceOrderCancellationRequest.version == expected_version,
                ServiceOrderCancellationRequest.status
                == OrderCancellationRequestStatus.PENDING_REVIEW.value,
            )
            .values(
                status=OrderCancellationRequestStatus.REJECTED.value,
                reviewed_by_user_id=reviewer_user_id,
                reviewed_by_username=reviewer_username,
                review_notes=review_notes,
                reviewed_at=reviewed_at,
                version=expected_version + 1,
            )
        )
        result = self.db.execute(stmt)
        return result.rowcount == 1

    def release_active_bookings_by_reference_inline(
        self,
        *,
        reference_code: str,
        service_type: str,
        now_utc: datetime,
    ) -> int:
        """
        Release CONFIRMED/IN_PROGRESS ResourceBookings inside the caller's single ACID transaction
        without calling commit() (avoiding ResourceBookingRepository.cancel_bookings_by_reference auto-commit).
        """
        stmt = (
            update(ResourceBooking)
            .where(
                ResourceBooking.reference_code == reference_code,
                ResourceBooking.service_type == service_type,
                ResourceBooking.status.in_(
                    [BookingStatus.CONFIRMED.value, BookingStatus.IN_PROGRESS.value]
                ),
            )
            .values(
                status=BookingStatus.CANCELLED.value,
                updated_at=now_utc,
            )
        )
        result = self.db.execute(stmt)
        return int(result.rowcount or 0)
