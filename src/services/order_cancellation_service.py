from datetime import datetime, timezone
import random
from typing import List, Optional, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.core.logging import get_logger
from src.core.security import PermissionDeniedError
from src.models.order_cancellation import (
    OrderCancellationRequestStatus,
    ServiceOrderCancellationRequest,
)
from src.models.rental_record import RentalStatus
from src.models.service_order import (
    ServiceOrder,
    ServiceOrderAuditAction,
    ServiceOrderStatus,
)
from src.models.trip import TripStatus
from src.models.user import UserRole
from src.models.warehouse_lot import WarehouseLotStatus
from src.repositories.order_cancellation_repo import OrderCancellationRepository
from src.repositories.service_order_repo import ServiceOrderRepository
from src.schemas.order_cancellation import OrderCancellationRequestItem
from src.schemas.service_order import ServiceOrderDetail
from src.services.customer_service import ConcurrencyConflictError

logger = get_logger("order_cancellation_service")
HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


class OrderCancellationService:
    """
    Service Layer for SAL-09 Controlled Pre-Execution Order Cancellation.
    Enforces BR-05, BR-13, BR-15, BR-16, BR-17, NFR-01, NFR-05, and NFR-12.
    """

    def __init__(self, db: Session):
        self.db = db
        self.cancel_repo = OrderCancellationRepository(db)
        self.order_repo = ServiceOrderRepository(db)

    @staticmethod
    def _now_utc() -> datetime:
        return datetime.now(timezone.utc).replace(tzinfo=None)

    @staticmethod
    def _format_hcm(dt: Optional[datetime]) -> str:
        if dt is None:
            return ""
        utc_dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
        return utc_dt.astimezone(HCM_TZ).strftime("%d/%m/%Y %H:%M")

    def _generate_unique_code(self, now_utc: datetime) -> str:
        date_str = now_utc.replace(tzinfo=timezone.utc).astimezone(HCM_TZ).strftime("%Y%m%d")
        for _ in range(30):
            candidate = f"CAN-{date_str}-{random.randint(1000, 9999)}"
            if not self.cancel_repo.exists_code(candidate):
                return candidate
        raise BusinessRuleViolationError("Không thể cấp mã đề xuất hủy đơn duy nhất, vui lòng thử lại.")

    @classmethod
    def to_item(
        cls,
        req: ServiceOrderCancellationRequest,
        *,
        order_code: str,
    ) -> OrderCancellationRequestItem:
        return OrderCancellationRequestItem(
            id=req.id,
            cancellation_code=req.cancellation_code,
            order_code=order_code,
            status=req.status,
            reason=req.reason,
            impact_summary=req.impact_summary,
            requested_by_username=req.requested_by_username,
            requested_at_display=cls._format_hcm(req.requested_at),
            reviewed_by_username=req.reviewed_by_username,
            review_notes=req.review_notes,
            reviewed_at_display=cls._format_hcm(req.reviewed_at) if req.reviewed_at else None,
            version=req.version,
        )

    def evaluate_cancellation_eligibility(self, order: ServiceOrder) -> Tuple[bool, Optional[str]]:
        """
        Evaluate SAL-09 BR-15 & SAL-08 pre-execution cancellation eligibility.
        Allows CONFIRMED pre-execution orders (FREIGHT UNASSIGNED/ASSIGNED, RENTAL UNASSIGNED/RESERVED,
        WAREHOUSE WAITING_RECEIPT) with collected_amount_vnd == 0 and no PENDING/APPROVED surcharges.
        Rejected surcharges do not block cancellation.
        """
        if order.status == ServiceOrderStatus.CANCELLED.value:
            return False, "Đơn dịch vụ đã ở trạng thái CANCELLED trước đó."

        if order.status != ServiceOrderStatus.CONFIRMED.value:
            return (
                False,
                f"Chỉ được hủy đơn trước thực hiện khi đơn ở trạng thái CONFIRMED (trạng thái hiện tại: {order.status}).",
            )

        if order.trip is not None:
            if order.trip.status not in {TripStatus.UNASSIGNED.value, TripStatus.ASSIGNED.value}:
                return (
                    False,
                    f"Không thể hủy đơn vận tải vì chuyến {order.trip.reference_code} đã bắt đầu thực hiện ({order.trip.status}) — vi phạm BR-15.",
                )
        elif order.rental_record is not None:
            if order.rental_record.status not in {
                RentalStatus.UNASSIGNED.value,
                RentalStatus.RESERVED.value,
            }:
                return (
                    False,
                    f"Không thể hủy đơn thuê xe vì hợp đồng {order.rental_record.rental_code} đã bàn giao/thực hiện ({order.rental_record.status}) — vi phạm BR-15.",
                )
        elif order.warehouse_lot is not None:
            if order.warehouse_lot.status != WarehouseLotStatus.WAITING_RECEIPT.value:
                return (
                    False,
                    f"Không thể hủy đơn lưu kho vì lô {order.warehouse_lot.lot_code} đã nhập/xử lý kho ({order.warehouse_lot.status}) — vi phạm BR-15.",
                )

        if int(order.collected_amount_vnd or 0) > 0:
            return (
                False,
                "Không thể hủy đơn vì đã ghi nhận khoản thanh toán thực thu từ khách hàng (BR-15).",
            )

        pending_cnt, approved_cnt = self.order_repo.get_blocking_surcharge_counts(order.id)
        if pending_cnt > 0 or approved_cnt > 0:
            return (
                False,
                "Không thể hủy đơn khi còn phụ phí đang chờ duyệt (PENDING) hoặc đã được duyệt (APPROVED); "
                "vui lòng xử lý dứt điểm phụ phí trước (SAL-08 / BR-15).",
            )

        return True, None

    def list_order_cancellation_requests(self, service_order_id: int, order_code: str) -> List[OrderCancellationRequestItem]:
        rows = self.cancel_repo.list_for_order(service_order_id)
        return [self.to_item(r, order_code=order_code) for r in rows]

    def propose_cancellation(
        self,
        order_code: str,
        *,
        reason: str,
        impact_summary: Optional[str] = None,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> OrderCancellationRequestItem:
        """SAL submits a pre-execution cancellation proposal (TPL-SAL-002, PENDING_REVIEW)."""
        if actor_role != UserRole.SAL.value:
            raise PermissionDeniedError(
                "Chỉ nhân viên kinh doanh (SAL) mới có quyền gửi đề xuất hủy đơn trước thực hiện."
            )

        order = self.order_repo.get_by_order_code(order_code)
        if order is None:
            raise EntityNotFoundError(f"Không tìm thấy đơn dịch vụ '{order_code.strip().upper()}'.")

        eligible, block_reason = self.evaluate_cancellation_eligibility(order)
        if not eligible:
            raise BusinessRuleViolationError(block_reason or "Đơn dịch vụ không đủ điều kiện đề xuất hủy.")

        cleaned_reason = (reason or "").strip()
        if len(cleaned_reason) < 5 or len(cleaned_reason) > 500:
            raise BusinessRuleViolationError(
                "Lý do đề xuất hủy đơn bắt buộc từ 5 đến 500 ký tự (NFR-12)."
            )
        cleaned_impact = (impact_summary or "").strip() or None

        now_utc = self._now_utc()
        cancellation_code = self._generate_unique_code(now_utc)

        try:
            entity = ServiceOrderCancellationRequest(
                cancellation_code=cancellation_code,
                service_order_id=order.id,
                status=OrderCancellationRequestStatus.PENDING_REVIEW.value,
                reason=cleaned_reason,
                impact_summary=cleaned_impact,
                requested_by_user_id=actor_user_id,
                requested_by_username=actor_username,
                requested_at=now_utc,
                version=1,
            )
            self.db.add(entity)
            self.db.flush()

            self.order_repo.add_audit_log(
                service_order_id=order.id,
                action=ServiceOrderAuditAction.CANCELLATION_REQUESTED.value,
                previous_status=order.status,
                new_status=order.status,
                actor_user_id=actor_user_id,
                actor_username=actor_username,
                reason=cleaned_reason,
                change_summary=(
                    f"SAL gửi đề xuất hủy đơn {cancellation_code} (TPL-SAL-002) chờ Quản lý (MGR) xem xét."
                ),
            )
            self.db.commit()
            self.db.refresh(entity)
        except Exception as exc:
            self.db.rollback()
            logger.error("Failed to propose cancellation for %s: %s", order.order_code, exc, exc_info=True)
            raise

        return self.to_item(entity, order_code=order.order_code)

    def cancel_order(
        self,
        order_code: str,
        *,
        reason: str,
        version: int,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> ServiceOrderDetail:
        """
        MGR atomically cancels an eligible ServiceOrder before operational execution (NFR-05, BR-15).
        Transitions ServiceOrder and linked operational record to CANCELLED, releases active
        ResourceBookings inline, marks PENDING_REVIEW proposals EXECUTED, zeros receivable (BR-13),
        and preserves snapshots/quotes/source ServiceRequest CONFIRMED (BR-05, BR-16).
        """
        if actor_role != UserRole.MGR.value:
            raise PermissionDeniedError(
                "Chỉ Quản lý (MGR) mới có quyền xác nhận hủy đơn dịch vụ trước thực hiện (NFR-01)."
            )

        cleaned_reason = (reason or "").strip()
        if len(cleaned_reason) < 5 or len(cleaned_reason) > 500:
            raise BusinessRuleViolationError(
                "Lý do hủy đơn bắt buộc phải có từ 5 đến 500 ký tự (NFR-12)."
            )

        order = self.order_repo.get_by_order_code(order_code)
        if order is None:
            raise EntityNotFoundError(f"Không tìm thấy đơn dịch vụ '{order_code.strip().upper()}'.")

        if order.status == ServiceOrderStatus.CANCELLED.value and order.version != version:
            raise ConcurrencyConflictError(
                f"Đơn {order.order_code} đã được cập nhật trạng thái trước đó, vui lòng tải lại."
            )

        eligible, block_reason = self.evaluate_cancellation_eligibility(order)
        if not eligible:
            raise BusinessRuleViolationError(block_reason or "Đơn dịch vụ không đủ điều kiện hủy (BR-15).")

        if order.version != version:
            raise ConcurrencyConflictError(
                f"Phiên bản hồ sơ đơn {order.order_code} đã thay đổi, vui lòng tải lại trang."
            )

        now_utc = self._now_utc()
        try:
            updated = self.order_repo.update_order_status_and_cancellation(
                order_id=order.id,
                expected_version=version,
                reason=cleaned_reason,
                actor_user_id=actor_user_id,
                actor_username=actor_username,
                cancelled_at=now_utc,
            )
            if not updated:
                self.db.rollback()
                raise ConcurrencyConflictError(
                    f"Xung đột đồng thời khi hủy đơn {order.order_code}, vui lòng tải lại trang."
                )

            has_linked_op = bool(
                order.linked_trip_id or order.linked_rental_id or order.linked_warehouse_lot_id
            )
            op_result = self.order_repo.cancel_operational_record_inline(
                order=order,
                now_utc=now_utc,
            )
            if has_linked_op and op_result is None:
                self.db.rollback()
                raise BusinessRuleViolationError(
                    "Bản ghi vận hành liên kết không còn ở trạng thái trước thực hiện (BR-15)."
                )

            released_bookings = 0
            op_desc = "Không có hồ sơ vận hành liên kết."
            if op_result is not None:
                op_type, ref_code = op_result
                if op_type in ("FREIGHT", "RENTAL"):
                    released_bookings = self.cancel_repo.release_active_bookings_by_reference_inline(
                        reference_code=ref_code,
                        service_type=op_type,
                        now_utc=now_utc,
                    )
                op_desc = f"Hủy {op_type} ({ref_code}) và giải phóng {released_bookings} booking."

            executed_cnt = self.cancel_repo.mark_pending_executed(
                service_order_id=order.id,
                reviewer_user_id=actor_user_id,
                reviewer_username=actor_username,
                review_notes=cleaned_reason,
                reviewed_at=now_utc,
            )

            self.order_repo.add_audit_log(
                service_order_id=order.id,
                action=ServiceOrderAuditAction.CANCELLED.value,
                previous_status=ServiceOrderStatus.CONFIRMED.value,
                new_status=ServiceOrderStatus.CANCELLED.value,
                actor_user_id=actor_user_id,
                actor_username=actor_username,
                reason=cleaned_reason,
                change_summary=(
                    f"MGR hủy đơn trước thực hiện: {op_desc} Đóng {executed_cnt} đề xuất hủy; "
                    f"điều chỉnh tổng phải thu về 0 VND (BR-13)."
                ),
            )
            self.db.commit()
        except (BusinessRuleViolationError, ConcurrencyConflictError):
            raise
        except Exception as exc:
            self.db.rollback()
            logger.error("Atomic order cancellation failed for %s: %s", order.order_code, exc, exc_info=True)
            raise

        self.db.expire_all()
        from src.services.service_order_service import ServiceOrderService

        return ServiceOrderService(self.db).get_order_detail(
            order.order_code,
            actor_role=actor_role,
        )

    def reject_cancellation_request(
        self,
        cancellation_code: str,
        *,
        review_notes: str,
        version: int,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> OrderCancellationRequestItem:
        """
        MGR rejects a PENDING_REVIEW cancellation proposal without modifying ServiceOrder status.
        Enforces NFR-01 (MGR only), NFR-12 (mandatory review notes), BR-17 audit trail, and optimistic locking.
        """
        if actor_role != UserRole.MGR.value:
            raise PermissionDeniedError(
                "Chỉ Quản lý (MGR) mới có quyền từ chối đề xuất hủy đơn (NFR-01)."
            )

        cleaned_notes = (review_notes or "").strip()
        if len(cleaned_notes) < 5 or len(cleaned_notes) > 500:
            raise BusinessRuleViolationError(
                "Ghi chú từ chối đề xuất hủy đơn bắt buộc từ 5 đến 500 ký tự (NFR-12)."
            )

        req_row = self.cancel_repo.get_by_code(cancellation_code)
        if req_row is None:
            raise EntityNotFoundError(
                f"Không tìm thấy đề xuất hủy đơn '{cancellation_code.strip().upper()}'."
            )

        order = req_row.service_order
        if req_row.status != OrderCancellationRequestStatus.PENDING_REVIEW.value or req_row.version != version:
            raise ConcurrencyConflictError(
                f"Đề xuất hủy đơn {req_row.cancellation_code} đã được xử lý trước đó hoặc thay đổi phiên bản."
            )

        if order is None or order.status != ServiceOrderStatus.CONFIRMED.value:
            raise BusinessRuleViolationError(
                "Không thể từ chối đề xuất vì đơn dịch vụ không còn ở trạng thái CONFIRMED."
            )

        now_utc = self._now_utc()
        try:
            updated = self.cancel_repo.reject_with_version_lock(
                cancellation_id=req_row.id,
                expected_version=version,
                reviewer_user_id=actor_user_id,
                reviewer_username=actor_username,
                review_notes=cleaned_notes,
                reviewed_at=now_utc,
            )
            if not updated:
                self.db.rollback()
                raise ConcurrencyConflictError(
                    f"Xung đột đồng thời khi từ chối đề xuất hủy đơn {req_row.cancellation_code}."
                )

            self.order_repo.add_audit_log(
                service_order_id=order.id,
                action=ServiceOrderAuditAction.CANCELLATION_REQUEST_REJECTED.value,
                previous_status=order.status,
                new_status=order.status,
                actor_user_id=actor_user_id,
                actor_username=actor_username,
                reason=cleaned_notes,
                change_summary=(
                    f"MGR từ chối đề xuất hủy đơn {req_row.cancellation_code}; "
                    f"đơn {order.order_code} giữ nguyên trạng thái CONFIRMED."
                ),
            )
            self.db.commit()
        except (BusinessRuleViolationError, ConcurrencyConflictError):
            raise
        except Exception as exc:
            self.db.rollback()
            logger.error("Failed to reject cancellation %s: %s", cancellation_code, exc, exc_info=True)
            raise

        self.db.expire_all()
        fresh = self.cancel_repo.get_by_code(req_row.cancellation_code)
        return self.to_item(fresh, order_code=order.order_code)

