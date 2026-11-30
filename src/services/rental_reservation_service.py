from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import os
import re
import threading
from typing import Callable, Dict, List, Literal, Optional, Tuple
import uuid
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from src.core.exceptions import (
    BusinessRuleViolationError,
    ConflictError,
    EntityNotFoundError,
    ScheduleConflictError,
)
from src.core.logging import get_logger
from src.core.security import PermissionDeniedError
from src.models.booking import BookingStatus, ResourceBooking, ResourceType, ServiceType
from src.models.rental_audit import RentalAuditAction
from src.models.rental_completion_exception import (
    CompletionExceptionAuditAction,
    RentalCompletionException,
)
from src.models.rental_evidence import RentalEvidence, RentalEvidenceStage
from src.models.rental_handover_note import RentalNoteStage
from src.models.rental_record import RentalRecord, RentalStatus
from src.models.service_order import ServiceOrder, ServiceOrderStatus
from src.models.truck import Truck, TruckStatus
from src.models.user import UserRole
from src.repositories.booking_repo import ResourceBookingRepository
from src.repositories.rental_repo import RentalRepository
from src.repositories.truck_repo import TruckRepository
from src.schemas.rental import (
    AvailableTruckItem,
    RentalAuditItem,
    RentalAvailabilityQuery,
    RentalCompleteRequest,
    RentalCompletionExceptionCreateRequest,
    RentalCompletionExceptionItem,
    RentalCompletionExceptionReviewRequest,
    RentalDetail,
    RentalEvidenceItem,
    RentalHandoverNoteCreateRequest,
    RentalHandoverNoteItem,
    RentalHandoverRequest,
    RentalModifyReservationRequest,
    RentalPaymentReadOnlySummary,
    RentalReleaseReservationRequest,
    RentalReserveRequest,
    RentalReturnNoteCreateRequest,
    RentalReturnRequest,
    RentalSummaryItem,
    RentalSurchargeViewItem,
)
from src.services.truck_service import TruckService

logger = get_logger("rental_reservation_service")
HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
_READ_ROLES = {UserRole.DSP.value, UserRole.SAL.value, UserRole.MGR.value}
_RESERVATION_LOCK = threading.RLock()

MAX_RENTAL_EVIDENCE_BYTES = 5 * 1024 * 1024  # 5 MB per NFR-07
RENTAL_EVIDENCE_DIR = os.path.join("src", "static", "uploads", "rental_evidence")
_RENTAL_EVIDENCE_SIGNATURES: Dict[str, Tuple[str, Callable[[bytes], bool]]] = {
    ".pdf": ("application/pdf", lambda raw: raw.startswith(b"%PDF")),
    ".jpg": ("image/jpeg", lambda raw: raw.startswith(b"\xff\xd8\xff")),
    ".jpeg": ("image/jpeg", lambda raw: raw.startswith(b"\xff\xd8\xff")),
    ".png": ("image/png", lambda raw: raw.startswith(b"\x89PNG\r\n\x1a\n")),
}


@dataclass
class UploadedRentalFile:
    """In-memory upload container passed cleanly from router/test to service layer (no UploadFile leak)."""

    filename: str
    content: bytes
    content_type: Optional[str] = None
    is_identity_copy: bool = False


class RentalReservationService:
    """
    Service Layer for RNT-01 Vehicle Availability Search & Pre-Handover Reservation.
    Enforces BR-05, BR-07, BR-08, BR-09, BR-16, BR-17, NFR-01, and NFR-05.
    """

    def __init__(self, db: Session):
        self.db = db
        self.rental_repo = RentalRepository(db)
        self.truck_repo = TruckRepository(db)
        self.booking_repo = ResourceBookingRepository(db)

    @staticmethod
    def _now_utc() -> datetime:
        return datetime.now(timezone.utc).replace(tzinfo=None)

    @staticmethod
    def _to_utc_naive(dt: datetime) -> datetime:
        if dt.tzinfo is None:
            return dt.replace(tzinfo=HCM_TZ).astimezone(timezone.utc).replace(tzinfo=None)
        return dt.astimezone(timezone.utc).replace(tzinfo=None)

    @staticmethod
    def _format_hcm(dt: Optional[datetime]) -> str:
        if dt is None:
            return ""
        utc_dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
        return utc_dt.astimezone(HCM_TZ).strftime("%d/%m/%Y %H:%M")

    @staticmethod
    def _format_hcm_iso(dt: Optional[datetime]) -> str:
        if dt is None:
            return ""
        utc_dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
        return utc_dt.astimezone(HCM_TZ).strftime("%Y-%m-%dT%H:%M")

    @staticmethod
    def _assert_read_access(actor_role: Optional[str]) -> None:
        if actor_role not in _READ_ROLES:
            raise PermissionDeniedError(
                "Chỉ vai trò DSP, SAL hoặc MGR mới có quyền xem thông tin hồ sơ thuê xe (NFR-01)."
            )

    @staticmethod
    def _assert_dsp_write(actor_role: Optional[str]) -> None:
        if actor_role != UserRole.DSP.value:
            raise PermissionDeniedError(
                "Chỉ nhân viên điều phối (DSP) mới có quyền tra cứu khả dụng và giữ xe thuê (NFR-01)."
            )

    @staticmethod
    def _serialize_conflicts(bookings: List[ResourceBooking]) -> List[dict]:
        return [
            {
                "id": b.id,
                "resource_type": b.resource_type,
                "resource_id": b.resource_id,
                "reference_code": b.reference_code,
                "service_type": b.service_type,
                "start_time": RentalReservationService._format_hcm(b.start_time),
                "end_time": RentalReservationService._format_hcm(b.end_time),
                "status": b.status,
            }
            for b in bookings
        ]

    @staticmethod
    def _evaluate_reserve_eligibility(
        rental: RentalRecord,
        order: Optional[ServiceOrder],
    ) -> Tuple[bool, Optional[str]]:
        if order is None:
            return (
                False,
                "Không thể giữ xe vì hồ sơ thuê chưa gắn với một đơn dịch vụ thuê xe đã xác nhận (BR-05).",
            )
        if order.status == ServiceOrderStatus.CANCELLED.value:
            return (
                False,
                f"Không thể giữ xe vì đơn dịch vụ {order.order_code} đã bị hủy (CANCELLED).",
            )
        if order.status != ServiceOrderStatus.CONFIRMED.value:
            return (
                False,
                f"Chỉ được giữ xe cho đơn dịch vụ đang ở trạng thái CONFIRMED (hiện tại: {order.status}).",
            )
        if rental.status == RentalStatus.RESERVED.value:
            return (
                False,
                "Hồ sơ thuê đã ở trạng thái RESERVED (đã gắn 1 xe). Để đổi xe hoặc đổi khung giờ trước bàn giao, vui lòng thực hiện theo RNT-02.",
            )
        if rental.status != RentalStatus.UNASSIGNED.value:
            return (
                False,
                f"Chỉ được giữ xe mới khi hồ sơ thuê ở trạng thái UNASSIGNED (hiện tại: {rental.status}).",
            )
        return True, None

    @staticmethod
    def _evaluate_modify_eligibility(
        rental: RentalRecord,
        order: Optional[ServiceOrder],
    ) -> Tuple[bool, Optional[str]]:
        if order is None:
            return (
                False,
                "Không thể đổi/bỏ giữ xe vì hồ sơ thuê chưa gắn đơn dịch vụ thuê xe hợp lệ (BR-05).",
            )
        if order.status == ServiceOrderStatus.CANCELLED.value:
            return (
                False,
                f"Không thể đổi/bỏ giữ xe vì đơn dịch vụ {order.order_code} đã bị hủy (CANCELLED).",
            )
        if order.status != ServiceOrderStatus.CONFIRMED.value:
            return (
                False,
                f"Chỉ được đổi/bỏ giữ xe khi đơn dịch vụ ở trạng thái CONFIRMED (hiện tại: {order.status}).",
            )
        if rental.status != RentalStatus.RESERVED.value:
            return (
                False,
                f"Chỉ hồ sơ thuê ở trạng thái RESERVED mới được đổi xe/khung giờ hoặc bỏ giữ (hiện tại: {rental.status}).",
            )
        return True, None

    @staticmethod
    def _evaluate_handover_eligibility(
        rental: RentalRecord,
        order: Optional[ServiceOrder],
    ) -> Tuple[bool, Optional[str]]:
        if order is None:
            return (
                False,
                "Không thể bàn giao xe vì hồ sơ thuê chưa gắn đơn dịch vụ thuê xe hợp lệ (BR-05).",
            )
        if order.status == ServiceOrderStatus.CANCELLED.value:
            return (
                False,
                f"Không thể bàn giao xe vì đơn dịch vụ {order.order_code} đã bị hủy (CANCELLED).",
            )
        if rental.status == RentalStatus.HANDED_OVER.value:
            return (
                False,
                "Biên bản bàn giao đã được xác nhận và khóa bất biến (HANDED_OVER).",
            )
        if order.status != ServiceOrderStatus.CONFIRMED.value:
            return (
                False,
                f"Chỉ được bàn giao xe khi đơn dịch vụ đang ở trạng thái CONFIRMED (hiện tại: {order.status}).",
            )
        if rental.status != RentalStatus.RESERVED.value:
            return (
                False,
                f"Chỉ hồ sơ thuê đang giữ xe (RESERVED) mới được lập biên bản bàn giao (hiện tại: {rental.status}).",
            )
        if not rental.assigned_truck_id or not rental.reserved_start_time or not rental.reserved_end_time:
            return (
                False,
                "Hồ sơ thuê chưa có thông tin xe giữ chỗ và khung thời gian giữ hợp lệ.",
            )
        return True, None

    @staticmethod
    def _evaluate_return_eligibility(
        rental: RentalRecord,
        order: Optional[ServiceOrder],
    ) -> Tuple[bool, Optional[str]]:
        if order is None:
            return (
                False,
                "Không thể ghi nhận trả xe vì hồ sơ thuê chưa gắn đơn dịch vụ thuê xe hợp lệ (BR-05).",
            )
        if order.status == ServiceOrderStatus.CANCELLED.value:
            return (
                False,
                f"Không thể ghi nhận trả xe vì đơn dịch vụ {order.order_code} đã bị hủy (CANCELLED).",
            )
        if rental.status == RentalStatus.RETURNED.value:
            return (
                False,
                "Biên bản nhận lại xe đã được xác nhận và khóa bất biến (RETURNED).",
            )
        if rental.status != RentalStatus.HANDED_OVER.value:
            return (
                False,
                f"Chỉ hồ sơ thuê đang ở trạng thái HANDED_OVER mới được ghi nhận trả xe (hiện tại: {rental.status}).",
            )
        return True, None

    def _evaluate_completion_eligibility(
        self,
        rental: RentalRecord,
        order: Optional[ServiceOrder],
    ) -> Tuple[bool, Optional[str]]:
        if order is None:
            return (
                False,
                "Không thể hoàn tất vì hồ sơ thuê chưa gắn đơn dịch vụ thuê xe hợp lệ.",
            )
        if order.status == ServiceOrderStatus.CANCELLED.value:
            return (
                False,
                f"Không thể hoàn tất vì đơn dịch vụ {order.order_code} đã bị hủy (CANCELLED).",
            )
        if rental.status == RentalStatus.COMPLETED.value:
            return (
                False,
                "Hồ sơ thuê xe đã hoàn tất và khóa bất biến (COMPLETED).",
            )
        if rental.status != RentalStatus.RETURNED.value:
            return (
                False,
                f"Chỉ hồ sơ đang ở trạng thái RETURNED mới được chốt hoàn tất (hiện tại: {rental.status}).",
            )

        evidences = rental.evidences or []
        ho_ev_count = sum(
            1 for e in evidences if e.stage == RentalEvidenceStage.HANDOVER.value
        )
        ret_ev_count = sum(
            1 for e in evidences if e.stage == RentalEvidenceStage.RETURN.value
        )
        has_handover_protocol = all([
            rental.actual_handover_at is not None,
            bool((rental.handover_receiver_name or "").strip()),
            rental.handover_odometer_km is not None,
            bool((rental.handover_body_condition or "").strip()),
            bool((rental.handover_fuel_level or "").strip()),
            bool((rental.handover_accessories or "").strip()),
            ho_ev_count >= 1,
        ])
        if not has_handover_protocol:
            return (
                False,
                "Thiếu dữ liệu hoặc bằng chứng của biên bản bàn giao xe (RNT-03 / TPL-RNT-001).",
            )

        has_return_protocol = all([
            rental.actual_return_at is not None,
            bool((rental.return_person_name or "").strip()),
            rental.return_odometer_km is not None,
            bool((rental.return_body_condition or "").strip()),
            bool((rental.return_fuel_level or "").strip()),
            bool((rental.return_accessories or "").strip()),
            ret_ev_count >= 1,
        ])
        if not has_return_protocol:
            return (
                False,
                "Thiếu dữ liệu hoặc bằng chứng của biên bản nhận lại xe (RNT-04 / TPL-RNT-001).",
            )

        from src.services.surcharge_service import SurchargeService

        pending_cnt = SurchargeService(self.db).repo.count_pending_for_order(order.id)
        if pending_cnt > 0:
            return (
                False,
                f"Đơn dịch vụ {order.order_code} vẫn còn {pending_cnt} đề nghị phụ phí ở trạng thái PENDING; "
                "cần Quản lý (MGR) phê duyệt hoặc từ chối hết trước khi hoàn tất đơn (SAL-08).",
            )
        return True, None

    @staticmethod
    def _format_duration_minutes(total_minutes: int) -> Optional[str]:
        if total_minutes <= 0:
            return None
        hours, mins = divmod(total_minutes, 60)
        if hours and mins:
            return f"{hours} giờ {mins} phút"
        if hours:
            return f"{hours} giờ"
        return f"{mins} phút"

    def _build_surcharges_and_payment_summary(
        self,
        order: Optional[ServiceOrder],
        *,
        actor_role: Optional[str],
    ) -> Tuple[List[RentalSurchargeViewItem], Optional[RentalPaymentReadOnlySummary]]:
        if order is None:
            return [], None

        from src.models.order_surcharge import SurchargeStatus
        from src.services.surcharge_service import SurchargeService

        raw_rows = self.rental_repo.get_order_surcharges(order.id)
        surcharge_items: List[RentalSurchargeViewItem] = []
        approved_vnd = 0
        rejected_vnd = 0
        approved_cnt = 0
        rejected_cnt = 0
        pending_cnt = 0

        for s in raw_rows:
            amt = int(s.amount_vnd)
            if s.status == SurchargeStatus.APPROVED.value:
                approved_vnd += amt
                approved_cnt += 1
            elif s.status == SurchargeStatus.REJECTED.value:
                rejected_vnd += amt
                rejected_cnt += 1
            else:
                pending_cnt += 1

            can_dl = SurchargeService.can_role_download_evidence(actor_role, s.service_type)
            surcharge_items.append(
                RentalSurchargeViewItem(
                    surcharge_code=s.surcharge_code,
                    reason=s.reason,
                    amount_vnd=amt,
                    status=s.status,
                    notes=s.notes,
                    requested_by_username=s.requested_by_username,
                    requested_by_role=s.requested_by_role,
                    requested_at_display=self._format_hcm(s.requested_at) or "",
                    reviewed_by_username=s.reviewed_by_username,
                    review_notes=s.review_notes,
                    reviewed_at_display=self._format_hcm(s.reviewed_at) if s.reviewed_at else None,
                    evidence_original_name=s.evidence_original_name,
                    can_download_evidence=can_dl,
                    download_url=f"/api/v1/sales/surcharges/{s.surcharge_code}/evidence",
                )
            )

        base_locked = int(order.locked_amount_vnd)
        collected = int(getattr(order, "collected_amount_vnd", 0) or 0)
        due_display = order.payment_due_date.strftime("%d/%m/%Y")

        if order.status == ServiceOrderStatus.CANCELLED.value:
            payment_summary = RentalPaymentReadOnlySummary(
                base_locked_amount_vnd=base_locked,
                approved_surcharge_vnd=0,
                rejected_surcharge_vnd=rejected_vnd,
                total_receivable_vnd=0,
                collected_amount_vnd=0,
                remaining_amount_vnd=0,
                payment_status="NOT_APPLICABLE",
                payment_due_date_display=due_display,
                is_payment_overdue=False,
                approved_surcharge_count=approved_cnt,
                rejected_surcharge_count=rejected_cnt,
                pending_surcharge_count=pending_cnt,
            )
        else:
            total_receivable = base_locked + approved_vnd
            remaining = max(0, total_receivable - collected)
            if collected <= 0:
                pay_status = "UNPAID"
            elif remaining == 0:
                pay_status = "PAID"
            else:
                pay_status = "PARTIALLY_PAID"
            today_hcm = datetime.now(HCM_TZ).date()
            is_pay_overdue = bool(today_hcm > order.payment_due_date and remaining > 0)
            payment_summary = RentalPaymentReadOnlySummary(
                base_locked_amount_vnd=base_locked,
                approved_surcharge_vnd=approved_vnd,
                rejected_surcharge_vnd=rejected_vnd,
                total_receivable_vnd=total_receivable,
                collected_amount_vnd=collected,
                remaining_amount_vnd=remaining,
                payment_status=pay_status,
                payment_due_date_display=due_display,
                is_payment_overdue=is_pay_overdue,
                approved_surcharge_count=approved_cnt,
                rejected_surcharge_count=rejected_cnt,
                pending_surcharge_count=pending_cnt,
            )
        return surcharge_items, payment_summary

    def _compute_overdue_metrics(
        self, rental: RentalRecord, now_utc: Optional[datetime] = None
    ) -> Tuple[bool, int, Optional[str]]:
        if rental.status != RentalStatus.HANDED_OVER.value or rental.reserved_end_time is None:
            return False, 0, None
        ref_now = now_utc or self._now_utc()
        if ref_now <= rental.reserved_end_time:
            return False, 0, None
        mins = max(1, int((ref_now - rental.reserved_end_time).total_seconds() // 60))
        return True, mins, self._format_duration_minutes(mins)

    def _to_summary(self, rental: RentalRecord, order: Optional[ServiceOrder]) -> RentalSummaryItem:
        cust = rental.customer
        truck = rental.assigned_truck
        is_overdue, overdue_minutes, overdue_display = self._compute_overdue_metrics(rental)
        return RentalSummaryItem(
            id=rental.id,
            rental_code=rental.rental_code,
            order_code=order.order_code if order else None,
            order_status=order.status if order else None,
            status=rental.status,
            customer_name=cust.name if cust else rental.recipient_name,
            customer_code=cust.customer_code if cust else None,
            desired_vehicle_type=rental.desired_vehicle_type,
            expected_start_display=self._format_hcm(rental.expected_start_time),
            expected_end_display=self._format_hcm(rental.expected_end_time),
            reserved_start_display=self._format_hcm(rental.reserved_start_time)
            if rental.reserved_start_time
            else None,
            reserved_end_display=self._format_hcm(rental.reserved_end_time)
            if rental.reserved_end_time
            else None,
            assigned_truck_id=rental.assigned_truck_id,
            assigned_truck_plate=truck.plate_number if truck else None,
            assigned_truck_type=truck.truck_type if truck else None,
            assigned_truck_capacity_kg=truck.capacity_kg if truck else None,
            is_overdue=is_overdue,
            overdue_minutes=overdue_minutes,
            overdue_duration_display=overdue_display,
            version=rental.version,
        )

    def _to_detail(
        self,
        rental: RentalRecord,
        order: Optional[ServiceOrder],
        *,
        actor_role: Optional[str] = None,
        idempotent_replay: bool = False,
        maintenance_applied: bool = False,
        maintenance_block_reason: Optional[str] = None,
        maintenance_conflicting_bookings: Optional[List[dict]] = None,
    ) -> RentalDetail:
        summary = self._to_summary(rental, order)
        eligible, block_reason = self._evaluate_reserve_eligibility(rental, order)
        mod_eligible, mod_block_reason = self._evaluate_modify_eligibility(rental, order)
        ho_eligible, ho_block_reason = self._evaluate_handover_eligibility(rental, order)
        ret_eligible, ret_block_reason = self._evaluate_return_eligibility(rental, order)
        cmp_eligible, cmp_block_reason = self._evaluate_completion_eligibility(rental, order)
        audit_items = []
        for a in rental.audit_logs or []:
            win_str = None
            if a.start_time and a.end_time:
                win_str = f"{self._format_hcm(a.start_time)} → {self._format_hcm(a.end_time)}"
            audit_items.append(
                RentalAuditItem(
                    id=a.id,
                    action=a.action,
                    previous_status=a.previous_status,
                    new_status=a.new_status,
                    truck_plate=a.truck_plate,
                    window_display=win_str,
                    actor_username=a.actor_username,
                    reason=a.reason,
                    customer_communication_note=a.customer_communication_note,
                    change_summary=a.change_summary,
                    created_at_display=self._format_hcm(a.created_at),
                )
            )

        all_evidences = [
            RentalEvidenceItem(
                id=ev.id,
                stage=ev.stage,
                file_name=ev.file_name,
                file_size_bytes=ev.file_size_bytes,
                mime_type=ev.mime_type,
                is_identity_copy=bool(ev.is_identity_copy),
                retention_expires_at_display=self._format_hcm(ev.retention_expires_at)
                if ev.retention_expires_at
                else None,
                uploaded_by_username=ev.uploaded_by_username,
                created_at_display=self._format_hcm(ev.created_at),
                download_url=f"/api/v1/rentals/{rental.rental_code}/evidence/{ev.id}/download",
            )
            for ev in (rental.evidences or [])
        ]
        handover_evidences = [
            e
            for e in all_evidences
            if e.stage in {RentalEvidenceStage.HANDOVER.value, RentalEvidenceStage.IDENTITY_VERIFICATION.value}
        ]
        return_evidences = [
            e for e in all_evidences if e.stage == RentalEvidenceStage.RETURN.value
        ]

        all_notes = [
            RentalHandoverNoteItem(
                id=hn.id,
                stage=hn.stage,
                note=hn.note,
                author_username=hn.author_username,
                created_at_display=self._format_hcm(hn.created_at),
            )
            for hn in (rental.handover_notes or [])
        ]
        handover_notes = [n for n in all_notes if n.stage == RentalNoteStage.HANDOVER.value]
        return_notes = [n for n in all_notes if n.stage == RentalNoteStage.RETURN.value]

        can_add_note = (
            actor_role == UserRole.DSP.value
            and rental.status in {RentalStatus.HANDED_OVER.value, RentalStatus.RETURNED.value}
        )
        can_add_return_note = (
            actor_role == UserRole.DSP.value
            and rental.status == RentalStatus.RETURNED.value
        )

        overdue_future_conflicts: List[dict] = []
        if summary.is_overdue and rental.assigned_truck_id:
            conflicts = self.booking_repo.get_overdue_future_conflicts_for_truck(
                truck_id=rental.assigned_truck_id,
                exclude_reference_code=rental.rental_code,
                reference_cutoff_utc=self._now_utc(),
            )
            overdue_future_conflicts = self._serialize_conflicts(conflicts)

        distance_km: Optional[int] = None
        if rental.return_odometer_km is not None and rental.handover_odometer_km is not None:
            distance_km = rental.return_odometer_km - rental.handover_odometer_km

        late_mins = int(rental.late_minutes or 0)
        surcharge_items, payment_summary = self._build_surcharges_and_payment_summary(
            order, actor_role=actor_role
        )
        surcharge_total = len(surcharge_items)
        surcharge_pending = (
            payment_summary.pending_surcharge_count if payment_summary else 0
        )

        return RentalDetail(
            **summary.model_dump(),
            rental_purpose=rental.rental_purpose,
            recipient_name=rental.recipient_name,
            recipient_phone=rental.recipient_phone,
            expected_start_iso=self._format_hcm_iso(rental.expected_start_time),
            expected_end_iso=self._format_hcm_iso(rental.expected_end_time),
            reserved_start_iso=self._format_hcm_iso(rental.reserved_start_time)
            if rental.reserved_start_time
            else None,
            reserved_end_iso=self._format_hcm_iso(rental.reserved_end_time)
            if rental.reserved_end_time
            else None,
            reserved_by_username=rental.reserved_by_username,
            reserved_at_display=self._format_hcm(rental.reserved_at)
            if rental.reserved_at
            else None,
            can_reserve=(eligible and actor_role == UserRole.DSP.value),
            reserve_block_reason=block_reason,
            can_modify_reservation=(mod_eligible and actor_role == UserRole.DSP.value),
            can_release_reservation=(mod_eligible and actor_role == UserRole.DSP.value),
            modify_block_reason=mod_block_reason,
            actual_handover_at_display=self._format_hcm(rental.actual_handover_at)
            if rental.actual_handover_at
            else None,
            actual_handover_at_iso=self._format_hcm_iso(rental.actual_handover_at)
            if rental.actual_handover_at
            else None,
            handover_recorded_at_display=self._format_hcm(rental.handover_recorded_at)
            if rental.handover_recorded_at
            else None,
            handover_by_username=rental.handover_by_username,
            handover_receiver_name=rental.handover_receiver_name,
            handover_receiver_phone=rental.handover_receiver_phone,
            handover_odometer_km=rental.handover_odometer_km,
            handover_body_condition=rental.handover_body_condition,
            handover_fuel_level=rental.handover_fuel_level,
            handover_accessories=rental.handover_accessories,
            identity_verification_required=bool(rental.identity_verification_required),
            identity_verification_note=rental.identity_verification_note,
            identity_doc_retention_until_display=self._format_hcm(rental.identity_doc_retention_until)
            if rental.identity_doc_retention_until
            else None,
            can_handover=(ho_eligible and actor_role == UserRole.DSP.value),
            handover_block_reason=ho_block_reason,
            can_add_handover_note=can_add_note,
            handover_evidences=handover_evidences,
            handover_notes=handover_notes,
            actual_return_at_display=self._format_hcm(rental.actual_return_at)
            if rental.actual_return_at
            else None,
            actual_return_at_iso=self._format_hcm_iso(rental.actual_return_at)
            if rental.actual_return_at
            else None,
            return_recorded_at_display=self._format_hcm(rental.return_recorded_at)
            if rental.return_recorded_at
            else None,
            return_by_username=rental.return_by_username,
            return_person_name=rental.return_person_name,
            return_person_phone=rental.return_person_phone,
            return_odometer_km=rental.return_odometer_km,
            distance_traveled_km=distance_km,
            return_body_condition=rental.return_body_condition,
            return_fuel_level=rental.return_fuel_level,
            return_accessories=rental.return_accessories,
            return_needs_maintenance=bool(rental.return_needs_maintenance),
            return_maintenance_note=rental.return_maintenance_note,
            late_minutes=late_mins,
            late_duration_display=self._format_duration_minutes(late_mins),
            overdue_future_conflicts=overdue_future_conflicts,
            maintenance_applied=maintenance_applied,
            maintenance_block_reason=maintenance_block_reason,
            maintenance_conflicting_bookings=maintenance_conflicting_bookings or [],
            can_return=(ret_eligible and actor_role == UserRole.DSP.value),
            return_block_reason=ret_block_reason,
            can_add_return_note=can_add_return_note,
            return_evidences=return_evidences,
            return_notes=return_notes,
            surcharge_count=surcharge_total,
            pending_surcharge_count=surcharge_pending,
            completed_at_display=self._format_hcm(rental.completed_at)
            if rental.completed_at
            else None,
            completed_by_username=rental.completed_by_username,
            completion_note=rental.completion_note,
            can_complete=(cmp_eligible and actor_role == UserRole.DSP.value),
            complete_block_reason=cmp_block_reason,
            can_create_completion_exception=(
                rental.status == RentalStatus.COMPLETED.value
                and actor_role in {UserRole.DSP.value, UserRole.SAL.value}
            ),
            surcharges=surcharge_items,
            payment_summary=payment_summary,
            completion_exceptions=[
                self._to_completion_exception_item(
                    ex, rental.rental_code, actor_role=actor_role
                )
                for ex in (rental.completion_exceptions or [])
            ],
            audit_logs=audit_items,
            idempotent_replay=idempotent_replay,
        )

    def _validate_window(
        self,
        *,
        start_time: Optional[datetime],
        end_time: Optional[datetime],
        fallback_start: datetime,
        fallback_end: datetime,
    ) -> Tuple[datetime, datetime]:
        start_utc = self._to_utc_naive(start_time) if start_time is not None else fallback_start
        end_utc = self._to_utc_naive(end_time) if end_time is not None else fallback_end

        if end_utc <= start_utc:
            raise BusinessRuleViolationError(
                "Thời gian kết thúc thuê xe phải lớn hơn thời gian bắt đầu (BR-07)."
            )

        now_floor = self._now_utc() - timedelta(minutes=5)
        if start_utc < now_floor:
            raise BusinessRuleViolationError(
                "Thời điểm bắt đầu giữ xe mới phải từ hiện tại trở đi, không được nằm trong quá khứ (Mục 5)."
            )
        return start_utc, end_utc

    def list_rentals(
        self,
        *,
        status: Optional[str] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 15,
        actor_role: Optional[str] = None,
    ) -> Tuple[List[RentalSummaryItem], int]:
        self._assert_read_access(actor_role)
        rows, orders_map, total = self.rental_repo.list_paginated(
            status=status,
            search=search,
            page=page,
            page_size=page_size,
        )
        return [self._to_summary(r, orders_map.get(r.id)) for r in rows], total

    def get_rental_detail(
        self,
        rental_code: str,
        *,
        actor_role: Optional[str] = None,
        idempotent_replay: bool = False,
    ) -> RentalDetail:
        self._assert_read_access(actor_role)
        rental = self.rental_repo.get_by_rental_code(rental_code)
        if rental is None:
            raise EntityNotFoundError(
                f"Không tìm thấy hồ sơ thuê xe '{rental_code.strip().upper()}'."
            )
        order = self.rental_repo.get_linked_order(rental.id)
        return self._to_detail(
            rental,
            order,
            actor_role=actor_role,
            idempotent_replay=idempotent_replay,
        )

    def search_available_trucks(
        self,
        rental_code: str,
        query: RentalAvailabilityQuery,
        *,
        actor_role: Optional[str] = None,
        mode: Literal["reserve", "modify"] = "reserve",
    ) -> List[AvailableTruckItem]:
        """Search ACTIVE trucks meeting type, capacity (BR-08), shared schedule (BR-07), and BR-09 release checks."""
        self._assert_dsp_write(actor_role)
        rental = self.rental_repo.get_by_rental_code(rental_code)
        if rental is None:
            raise EntityNotFoundError(
                f"Không tìm thấy hồ sơ thuê xe '{rental_code.strip().upper()}'."
            )
        order = self.rental_repo.get_linked_order(rental.id)
        if mode == "modify":
            eligible, block_reason = self._evaluate_modify_eligibility(rental, order)
            fb_start = rental.reserved_start_time or rental.expected_start_time
            fb_end = rental.reserved_end_time or rental.expected_end_time
        else:
            eligible, block_reason = self._evaluate_reserve_eligibility(rental, order)
            fb_start = rental.expected_start_time
            fb_end = rental.expected_end_time

        if not eligible:
            raise BusinessRuleViolationError(block_reason or "Hồ sơ thuê không đủ điều kiện tìm xe.")

        start_utc, end_utc = self._validate_window(
            start_time=query.start_time,
            end_time=query.end_time,
            fallback_start=fb_start,
            fallback_end=fb_end,
        )

        trucks, _ = self.truck_repo.filter_trucks(
            status=TruckStatus.ACTIVE.value,
            search=query.truck_type,
            skip=0,
            limit=500,
        )
        results: List[AvailableTruckItem] = []
        for t in trucks:
            if query.min_capacity_kg is not None and t.capacity_kg < query.min_capacity_kg:
                continue
            unreleased = self.booking_repo.get_unreleased_blocking_bookings(
                ResourceType.TRUCK.value,
                t.id,
                exclude_reference_code=rental.rental_code,
            )
            if unreleased:
                continue
            overlaps = self.booking_repo.get_overlapping_bookings(
                ResourceType.TRUCK.value,
                t.id,
                start_utc,
                end_utc,
                exclude_reference_code=rental.rental_code,
            )
            if overlaps:
                continue
            results.append(
                AvailableTruckItem(
                    id=t.id,
                    plate_number=t.plate_number,
                    truck_type=t.truck_type,
                    capacity_kg=t.capacity_kg,
                    description=t.description,
                    status=t.status,
                )
            )
        return results

    def reserve_vehicle(
        self,
        rental_code: str,
        payload: RentalReserveRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> RentalDetail:
        """
        Atomically reserve a single ACTIVE truck on the shared ResourceBooking table (UNASSIGNED -> RESERVED).
        Serialized with _RESERVATION_LOCK + SQL optimistic version lock + idempotency replay (NFR-05).
        """
        self._assert_dsp_write(actor_role)

        start_utc = self._to_utc_naive(payload.start_time)
        end_utc = self._to_utc_naive(payload.end_time)
        if end_utc <= start_utc:
            raise BusinessRuleViolationError(
                "Thời gian kết thúc thuê xe phải lớn hơn thời gian bắt đầu (BR-07)."
            )
        now_floor = self._now_utc() - timedelta(minutes=5)
        if start_utc < now_floor:
            raise BusinessRuleViolationError(
                "Thời điểm bắt đầu giữ xe mới phải từ hiện tại trở đi, không được nằm trong quá khứ (Mục 5)."
            )

        with _RESERVATION_LOCK:
            self.db.expire_all()
            rental = self.rental_repo.get_by_rental_code(rental_code)
            if rental is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy hồ sơ thuê xe '{rental_code.strip().upper()}'."
                )

            order = self.rental_repo.get_linked_order(rental.id)

            # Fast-path idempotent double-submit check when RESERVED with identical truck & window
            if (
                rental.status == RentalStatus.RESERVED.value
                and rental.assigned_truck_id == payload.truck_id
                and rental.reserved_start_time == start_utc
                and rental.reserved_end_time == end_utc
                and order is not None
                and order.status == ServiceOrderStatus.CONFIRMED.value
            ):
                logger.info(
                    "Idempotent replay of rental reservation %s for truck_id=%s",
                    rental.rental_code,
                    payload.truck_id,
                )
                return self._to_detail(rental, order, actor_role=actor_role, idempotent_replay=True)

            eligible, block_reason = self._evaluate_reserve_eligibility(rental, order)
            if not eligible:
                raise BusinessRuleViolationError(block_reason or "Hồ sơ thuê không đủ điều kiện giữ xe.")

            if rental.version != payload.version:
                raise ConflictError(
                    f"Hồ sơ thuê {rental.rental_code} vừa được cập nhật ở phiên khác, vui lòng tải lại trang."
                )

            truck = self.truck_repo.get_by_id(payload.truck_id)
            if truck is None:
                raise EntityNotFoundError(f"Xe tải ID {payload.truck_id} không tồn tại.")

            if truck.status != TruckStatus.ACTIVE.value:
                raise BusinessRuleViolationError(
                    f"Xe {truck.plate_number} không ở trạng thái sẵn sàng (ACTIVE) theo BR-08 (hiện tại: {truck.status})."
                )

            unreleased = self.booking_repo.get_unreleased_blocking_bookings(
                ResourceType.TRUCK.value,
                truck.id,
                exclude_reference_code=rental.rental_code,
            )
            if unreleased:
                raise ScheduleConflictError(
                    f"Xe {truck.plate_number} đang có công việc chưa trả/giải phóng thực tế (BR-09).",
                    conflicting_bookings=self._serialize_conflicts(unreleased),
                )

            overlapping = self.booking_repo.get_overlapping_bookings(
                ResourceType.TRUCK.value,
                truck.id,
                start_utc,
                end_utc,
                exclude_reference_code=rental.rental_code,
            )
            if overlapping:
                raise ScheduleConflictError(
                    f"Xe {truck.plate_number} không còn phù hợp vì vừa bị giữ hoặc trùng lịch trong khung giờ này (BR-07 / BR-08).",
                    conflicting_bookings=self._serialize_conflicts(overlapping),
                )

            now_utc = self._now_utc()
            try:
                updated = self.rental_repo.reserve_with_version_lock(
                    rental_id=rental.id,
                    expected_version=payload.version,
                    truck_id=truck.id,
                    start_time=start_utc,
                    end_time=end_utc,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    now_utc=now_utc,
                )
                if not updated:
                    self.db.rollback()
                    raise ConflictError(
                        f"Xung đột đồng thời khi giữ xe cho hồ sơ {rental.rental_code}, vui lòng tải lại."
                    )

                self.booking_repo.add_rental_booking_inline(
                    truck_id=truck.id,
                    rental_code=rental.rental_code,
                    start_time=start_utc,
                    end_time=end_utc,
                    now_utc=now_utc,
                )
                self.rental_repo.sync_order_operational_status(
                    rental_record_id=rental.id,
                    operational_status=RentalStatus.RESERVED.value,
                )
                self.rental_repo.add_audit_log(
                    rental_record_id=rental.id,
                    action=RentalAuditAction.RESERVE_CREATED.value,
                    previous_status=RentalStatus.UNASSIGNED.value,
                    new_status=RentalStatus.RESERVED.value,
                    truck_id=truck.id,
                    truck_plate=truck.plate_number,
                    start_time=start_utc,
                    end_time=end_utc,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    reason=payload.notes,
                    change_summary=(
                        f"DSP giữ xe {truck.plate_number} ({truck.truck_type}, {truck.capacity_kg:,} kg) "
                        f"từ {self._format_hcm(start_utc)} đến {self._format_hcm(end_utc)}."
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
            except (BusinessRuleViolationError, ConflictError, ScheduleConflictError):
                raise
            except Exception as exc:
                self.db.rollback()
                logger.error(
                    "Atomic vehicle reservation failed for %s: %s",
                    rental.rental_code,
                    exc,
                    exc_info=True,
                )
                raise

        self.db.expire_all()
        return self.get_rental_detail(rental.rental_code, actor_role=actor_role)



    def release_reservation(
        self,
        rental_code: str,
        payload: RentalReleaseReservationRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> RentalDetail:
        """
        RNT-02: Atomically release a RESERVED truck back to UNASSIGNED before handover.
        Releases shared ResourceBooking(s) and syncs ServiceOrder.operational_status = UNASSIGNED,
        while keeping ServiceOrder.status == CONFIRMED untouched (order cancellation belongs to SAL-09).
        """
        self._assert_dsp_write(actor_role)

        cleaned_reason = (payload.reason or "").strip()
        cleaned_comm = (payload.customer_communication_note or "").strip()
        if len(cleaned_reason) < 5 or len(cleaned_comm) < 5:
            raise BusinessRuleViolationError(
                "Cần nhập đầy đủ lý do bỏ giữ xe và ghi chú trao đổi với khách hàng (tối thiểu 5 ký tự)."
            )

        with _RESERVATION_LOCK:
            self.db.expire_all()
            rental = self.rental_repo.get_by_rental_code(rental_code)
            if rental is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy hồ sơ thuê xe '{rental_code.strip().upper()}'."
                )

            order = self.rental_repo.get_linked_order(rental.id)
            eligible, block_reason = self._evaluate_modify_eligibility(rental, order)
            if not eligible:
                raise BusinessRuleViolationError(block_reason or "Hồ sơ thuê không đủ điều kiện bỏ giữ xe.")

            if rental.version != payload.version:
                raise ConflictError(
                    f"Hồ sơ thuê {rental.rental_code} vừa được cập nhật ở phiên khác, vui lòng tải lại trang."
                )

            old_truck_id = rental.assigned_truck_id
            old_plate = rental.assigned_truck.plate_number if rental.assigned_truck else "-"
            old_start = rental.reserved_start_time
            old_end = rental.reserved_end_time
            old_win = (
                f"{self._format_hcm(old_start)} → {self._format_hcm(old_end)}"
                if old_start and old_end
                else "-"
            )
            now_utc = self._now_utc()

            try:
                updated = self.rental_repo.release_with_version_lock(
                    rental_id=rental.id,
                    expected_version=payload.version,
                    now_utc=now_utc,
                )
                if not updated:
                    self.db.rollback()
                    raise ConflictError(
                        f"Xung đột đồng thời khi bỏ giữ xe cho {rental.rental_code}, vui lòng tải lại."
                    )

                self.booking_repo.cancel_bookings_by_reference_inline(
                    reference_code=rental.rental_code,
                    service_type=ServiceType.RENTAL.value,
                    now_utc=now_utc,
                )
                self.rental_repo.sync_order_operational_status(
                    rental_record_id=rental.id,
                    operational_status=RentalStatus.UNASSIGNED.value,
                )
                self.rental_repo.add_audit_log(
                    rental_record_id=rental.id,
                    action=RentalAuditAction.RESERVE_RELEASED.value,
                    previous_status=RentalStatus.RESERVED.value,
                    new_status=RentalStatus.UNASSIGNED.value,
                    truck_id=old_truck_id,
                    truck_plate=old_plate,
                    start_time=old_start,
                    end_time=old_end,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    reason=cleaned_reason,
                    customer_communication_note=cleaned_comm,
                    change_summary=(
                        f"Bỏ giữ xe {old_plate} ({old_win}); đưa hồ sơ về UNASSIGNED "
                        f"nhưng giữ nguyên đơn {order.order_code if order else '-'} ở CONFIRMED."
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
            except (BusinessRuleViolationError, ConflictError):
                raise
            except Exception as exc:
                self.db.rollback()
                logger.error(
                    "Atomic reservation release failed for %s: %s",
                    rental.rental_code,
                    exc,
                    exc_info=True,
                )
                raise

        self.db.expire_all()
        return self.get_rental_detail(rental.rental_code, actor_role=actor_role)



    def modify_reservation(
        self,
        rental_code: str,
        payload: RentalModifyReservationRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> RentalDetail:
        """
        RNT-02: Atomically change assigned truck and/or reservation window on a RESERVED rental.
        Validates BR-05, BR-07, BR-08, BR-09, and NFR-12 before mutating old bookings;
        executes under _RESERVATION_LOCK so failure never loses the previous reservation (NFR-05).
        """
        self._assert_dsp_write(actor_role)

        cleaned_reason = (payload.reason or "").strip()
        cleaned_comm = (payload.customer_communication_note or "").strip()
        if len(cleaned_reason) < 5 or len(cleaned_comm) < 5:
            raise BusinessRuleViolationError(
                "Cần nhập đầy đủ lý do thay đổi và ghi chú trao đổi với khách hàng (tối thiểu 5 ký tự)."
            )

        start_utc = self._to_utc_naive(payload.start_time)
        end_utc = self._to_utc_naive(payload.end_time)
        if end_utc <= start_utc:
            raise BusinessRuleViolationError(
                "Thời gian kết thúc thuê xe mới phải lớn hơn thời gian bắt đầu (BR-07)."
            )
        now_floor = self._now_utc() - timedelta(minutes=5)
        if start_utc < now_floor:
            raise BusinessRuleViolationError(
                "Thời điểm bắt đầu giữ xe mới phải từ hiện tại trở đi, không được nằm trong quá khứ (Mục 5)."
            )

        with _RESERVATION_LOCK:
            self.db.expire_all()
            rental = self.rental_repo.get_by_rental_code(rental_code)
            if rental is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy hồ sơ thuê xe '{rental_code.strip().upper()}'."
                )

            order = self.rental_repo.get_linked_order(rental.id)
            eligible, block_reason = self._evaluate_modify_eligibility(rental, order)
            if not eligible:
                raise BusinessRuleViolationError(block_reason or "Hồ sơ thuê không đủ điều kiện đổi giữ xe.")

            if rental.version != payload.version:
                raise ConflictError(
                    f"Hồ sơ thuê {rental.rental_code} vừa được cập nhật ở phiên khác, vui lòng tải lại trang."
                )

            if (
                rental.assigned_truck_id == payload.truck_id
                and rental.reserved_start_time == start_utc
                and rental.reserved_end_time == end_utc
            ):
                raise BusinessRuleViolationError(
                    "Thông tin xe và khung thời gian mới trùng khớp hoàn toàn với lịch giữ hiện tại."
                )

            truck = self.truck_repo.get_by_id(payload.truck_id)
            if truck is None:
                raise EntityNotFoundError(f"Xe tải ID {payload.truck_id} không tồn tại.")

            if truck.status != TruckStatus.ACTIVE.value:
                raise BusinessRuleViolationError(
                    f"Xe {truck.plate_number} không ở trạng thái sẵn sàng (ACTIVE) theo BR-08 (hiện tại: {truck.status})."
                )

            unreleased = self.booking_repo.get_unreleased_blocking_bookings(
                ResourceType.TRUCK.value,
                truck.id,
                exclude_reference_code=rental.rental_code,
            )
            if unreleased:
                raise ScheduleConflictError(
                    f"Xe {truck.plate_number} đang có công việc chưa trả/giải phóng thực tế (BR-09); giữ nguyên giữ chỗ cũ.",
                    conflicting_bookings=self._serialize_conflicts(unreleased),
                )

            overlapping = self.booking_repo.get_overlapping_bookings(
                ResourceType.TRUCK.value,
                truck.id,
                start_utc,
                end_utc,
                exclude_reference_code=rental.rental_code,
            )
            if overlapping:
                raise ScheduleConflictError(
                    f"Xe {truck.plate_number} bị trùng lịch trong khung giờ mới (BR-07); hệ thống giữ nguyên giữ chỗ cũ.",
                    conflicting_bookings=self._serialize_conflicts(overlapping),
                )

            old_plate = rental.assigned_truck.plate_number if rental.assigned_truck else "-"
            old_win = (
                f"{self._format_hcm(rental.reserved_start_time)} → {self._format_hcm(rental.reserved_end_time)}"
                if rental.reserved_start_time and rental.reserved_end_time
                else "-"
            )
            new_win = f"{self._format_hcm(start_utc)} → {self._format_hcm(end_utc)}"
            now_utc = self._now_utc()

            try:
                updated = self.rental_repo.modify_reservation_with_version_lock(
                    rental_id=rental.id,
                    expected_version=payload.version,
                    truck_id=truck.id,
                    start_time=start_utc,
                    end_time=end_utc,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    now_utc=now_utc,
                )
                if not updated:
                    self.db.rollback()
                    raise ConflictError(
                        f"Xung đột đồng thời khi đổi giữ xe cho {rental.rental_code}, vui lòng tải lại."
                    )

                self.booking_repo.cancel_bookings_by_reference_inline(
                    reference_code=rental.rental_code,
                    service_type=ServiceType.RENTAL.value,
                    now_utc=now_utc,
                )
                self.booking_repo.add_rental_booking_inline(
                    truck_id=truck.id,
                    rental_code=rental.rental_code,
                    start_time=start_utc,
                    end_time=end_utc,
                    now_utc=now_utc,
                )
                self.rental_repo.add_audit_log(
                    rental_record_id=rental.id,
                    action=RentalAuditAction.RESERVE_UPDATED.value,
                    previous_status=RentalStatus.RESERVED.value,
                    new_status=RentalStatus.RESERVED.value,
                    truck_id=truck.id,
                    truck_plate=truck.plate_number,
                    start_time=start_utc,
                    end_time=end_utc,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    reason=cleaned_reason,
                    customer_communication_note=cleaned_comm,
                    change_summary=(
                        f"Đổi giữ xe từ [{old_plate} | {old_win}] sang [{truck.plate_number} | {new_win}]."
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
            except (BusinessRuleViolationError, ConflictError, ScheduleConflictError):
                raise
            except Exception as exc:
                self.db.rollback()
                logger.error(
                    "Atomic reservation modify failed for %s: %s",
                    rental.rental_code,
                    exc,
                    exc_info=True,
                )
                raise

        self.db.expire_all()
        return self.get_rental_detail(rental.rental_code, actor_role=actor_role)



    @staticmethod
    def _sanitize_original_filename(filename: Optional[str]) -> str:
        base = os.path.basename((filename or "").strip())
        cleaned = re.sub(r"[^A-Za-z0-9_.\-]+", "_", base).strip("._")
        return cleaned[:200] or "handover_evidence"

    @classmethod
    def _validate_handover_files(
        cls,
        files: List[UploadedRentalFile],
        *,
        identity_verification_required: bool,
    ) -> List[Tuple[str, str, str, bytes, bool]]:
        non_empty_inputs: List[UploadedRentalFile] = []
        for uf in files or []:
            has_name = bool((uf.filename or "").strip())
            if not has_name and len(uf.content or b"") == 0:
                continue
            non_empty_inputs.append(uf)

        non_id_count = sum(1 for uf in non_empty_inputs if not uf.is_identity_copy)
        if non_id_count < 1:
            raise BusinessRuleViolationError(
                "Bắt buộc đính kèm ít nhất một ảnh hiện trạng hoặc bản quét biên bản bàn giao (PDF/JPG/PNG, tối đa 5 MB) theo NFR-07."
            )

        validated: List[Tuple[str, str, str, bytes, bool]] = []
        for uf in non_empty_inputs:
            if uf.is_identity_copy and not identity_verification_required:
                raise BusinessRuleViolationError(
                    "Không thu thập/lưu bản sao giấy tờ định danh khi hợp đồng và quy trình xác minh không yêu cầu (RNT-03)."
                )
            raw = uf.content or b""
            if len(raw) == 0:
                raise BusinessRuleViolationError("Tệp bằng chứng đính kèm bị rỗng (NFR-07).")
            if len(raw) > MAX_RENTAL_EVIDENCE_BYTES:
                raise BusinessRuleViolationError(
                    "Tệp bằng chứng bàn giao vượt quá dung lượng tối đa 5 MB/tệp (NFR-07)."
                )
            safe_orig = cls._sanitize_original_filename(uf.filename)
            _, ext = os.path.splitext(safe_orig.lower())
            rule = _RENTAL_EVIDENCE_SIGNATURES.get(ext)
            if rule is None:
                raise BusinessRuleViolationError(
                    "Tệp bằng chứng chỉ chấp nhận định dạng PDF, JPG hoặc PNG (NFR-07)."
                )
            canonical_mime, sig_checker = rule
            if not sig_checker(raw):
                raise BusinessRuleViolationError(
                    "Nội dung tệp không khớp định dạng PDF/JPG/PNG hợp lệ (NFR-07)."
                )
            stored_name = f"{uuid.uuid4().hex}{ext}"
            validated.append((safe_orig, stored_name, canonical_mime, raw, bool(uf.is_identity_copy)))
        return validated

    def confirm_handover(
        self,
        rental_code: str,
        payload: RentalHandoverRequest,
        files: List[UploadedRentalFile],
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> RentalDetail:
        """
        RNT-03: Atomically confirm physical vehicle handover (RESERVED -> HANDED_OVER)
        with TPL-RNT-001 data and >= 1 validated NFR-07 evidence attachment.
        Enforces BR-08, BR-09, strict handover window, NFR-05 idempotency/locking,
        and RNT-03 identity document retention policy.
        """
        self._assert_dsp_write(actor_role)

        # Validate attached files early when submitted so corrupt/oversized payloads fail fast
        has_any_named_file = any(
            bool((uf.filename or "").strip()) or len(uf.content or b"") > 0 for uf in (files or [])
        )
        validated_files: Optional[List[Tuple[str, str, str, bytes, bool]]] = None
        if has_any_named_file:
            validated_files = self._validate_handover_files(
                files,
                identity_verification_required=payload.identity_verification_required,
            )

        actual_utc = self._to_utc_naive(payload.actual_handover_at)
        now_utc = self._now_utc()
        if actual_utc > now_utc + timedelta(seconds=60):
            raise BusinessRuleViolationError(
                "Thời điểm bàn giao thực tế không được nằm ở tương lai (Asia/Ho_Chi_Minh)."
            )

        written_disk_paths: List[str] = []

        with _RESERVATION_LOCK:
            self.db.expire_all()
            rental = self.rental_repo.get_by_rental_code(rental_code)
            if rental is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy hồ sơ thuê xe '{rental_code.strip().upper()}'."
                )

            # Safe replay check (NFR-05): double-submit with matching idempotency_key returns existing HANDED_OVER detail
            if (
                rental.status == RentalStatus.HANDED_OVER.value
                and payload.idempotency_key
                and rental.handover_idempotency_key == payload.idempotency_key
            ):
                return self.get_rental_detail(
                    rental.rental_code,
                    actor_role=actor_role,
                    idempotent_replay=True,
                )

            order = self.rental_repo.get_linked_order(rental.id)
            eligible, block_reason = self._evaluate_handover_eligibility(rental, order)
            if not eligible:
                raise BusinessRuleViolationError(
                    block_reason or "Hồ sơ thuê không đủ điều kiện lập biên bản bàn giao."
                )

            if rental.version != payload.version:
                raise ConflictError(
                    f"Hồ sơ thuê {rental.rental_code} vừa được cập nhật ở phiên khác, vui lòng tải lại trang."
                )

            if actual_utc < rental.reserved_start_time or actual_utc >= rental.reserved_end_time:
                raise BusinessRuleViolationError(
                    "Thời điểm bàn giao thực tế nằm ngoài khung thời gian giữ xe đã xác nhận "
                    f"({self._format_hcm(rental.reserved_start_time)} → {self._format_hcm(rental.reserved_end_time)}). "
                    "Vui lòng điều chỉnh lịch giữ chỗ hợp lệ qua RNT-02 trước; hệ thống không âm thầm tạo chồng lịch."
                )

            if validated_files is None:
                validated_files = self._validate_handover_files(
                    files,
                    identity_verification_required=payload.identity_verification_required,
                )

            truck = self.truck_repo.get_by_id(rental.assigned_truck_id)
            if truck is None:
                raise EntityNotFoundError("Xe tải gắn với hồ sơ thuê không còn tồn tại.")
            if truck.status != TruckStatus.ACTIVE.value:
                raise BusinessRuleViolationError(
                    f"Xe {truck.plate_number} không ở trạng thái sẵn sàng (ACTIVE) theo BR-08 (hiện tại: {truck.status})."
                )

            unreleased = self.booking_repo.get_unreleased_blocking_bookings(
                ResourceType.TRUCK.value,
                truck.id,
                exclude_reference_code=rental.rental_code,
            )
            if unreleased:
                raise ScheduleConflictError(
                    f"Xe {truck.plate_number} đang bận ở công việc khác chưa trả/giải phóng thực tế (BR-09).",
                    conflicting_bookings=self._serialize_conflicts(unreleased),
                )

            if self.rental_repo.has_active_handover_for_truck(truck.id, exclude_rental_id=rental.id):
                raise ScheduleConflictError(
                    f"Xe {truck.plate_number} đang được bàn giao cho một hồ sơ thuê khác chưa nhận lại (RNT-03 / BR-09)."
                )

            overlapping = self.booking_repo.get_overlapping_bookings(
                ResourceType.TRUCK.value,
                truck.id,
                rental.reserved_start_time,
                rental.reserved_end_time,
                exclude_reference_code=rental.rental_code,
            )
            if overlapping:
                raise ScheduleConflictError(
                    f"Xe {truck.plate_number} phát hiện xung đột lịch giữ chỗ khác (BR-07).",
                    conflicting_bookings=self._serialize_conflicts(overlapping),
                )

            has_id_copy = any(item[4] for item in validated_files)
            retention_until: Optional[datetime] = None
            if payload.identity_verification_required and (has_id_copy or payload.identity_doc_retention_days):
                days = payload.identity_doc_retention_days or 90
                retention_until = now_utc + timedelta(days=days)

            target_dir = os.path.join(RENTAL_EVIDENCE_DIR, rental.rental_code)
            os.makedirs(target_dir, exist_ok=True)
            saved_evidence_rows: List[Tuple[str, str, int, str, bool]] = []
            try:
                for safe_orig, stored_name, canonical_mime, raw, is_id_copy in validated_files:
                    disk_path = os.path.join(target_dir, stored_name)
                    with open(disk_path, "wb") as fp:
                        fp.write(raw)
                    written_disk_paths.append(disk_path)
                    rel_path = os.path.join("uploads", "rental_evidence", rental.rental_code, stored_name).replace("\\", "/")
                    saved_evidence_rows.append((rel_path, safe_orig, len(raw), canonical_mime, is_id_copy))

                updated = self.rental_repo.confirm_handover_with_version_lock(
                    rental_id=rental.id,
                    expected_version=payload.version,
                    actual_handover_at=actual_utc,
                    handover_recorded_at=now_utc,
                    handover_by_user_id=actor_user_id,
                    handover_by_username=actor_username,
                    handover_receiver_name=payload.receiver_name,
                    handover_receiver_phone=payload.receiver_phone,
                    handover_odometer_km=payload.odometer_km,
                    handover_body_condition=payload.body_condition,
                    handover_fuel_level=payload.fuel_level,
                    handover_accessories=payload.accessories,
                    handover_idempotency_key=payload.idempotency_key,
                    identity_verification_required=payload.identity_verification_required,
                    identity_verification_note=payload.identity_verification_note,
                    identity_doc_retention_until=retention_until,
                )
                if not updated:
                    self.db.rollback()
                    raise ConflictError(
                        f"Xung đột đồng thời khi xác nhận bàn giao cho {rental.rental_code}, vui lòng tải lại."
                    )

                self.booking_repo.transition_bookings_status_inline(
                    reference_code=rental.rental_code,
                    service_type=ServiceType.RENTAL.value,
                    from_status=BookingStatus.CONFIRMED.value,
                    to_status=BookingStatus.IN_PROGRESS.value,
                    now_utc=now_utc,
                )
                self.rental_repo.sync_order_in_progress_handover(rental_record_id=rental.id)

                for rel_path, safe_orig, size_bytes, canonical_mime, is_id_copy in saved_evidence_rows:
                    self.rental_repo.add_evidence(
                        rental_record_id=rental.id,
                        stage=(
                            RentalEvidenceStage.IDENTITY_VERIFICATION.value
                            if is_id_copy
                            else RentalEvidenceStage.HANDOVER.value
                        ),
                        file_path=rel_path,
                        file_name=safe_orig,
                        file_size_bytes=size_bytes,
                        mime_type=canonical_mime,
                        is_identity_copy=is_id_copy,
                        retention_expires_at=(retention_until if is_id_copy else None),
                        uploaded_by_user_id=actor_user_id,
                        uploaded_by_username=actor_username,
                        created_at=now_utc,
                    )

                self.rental_repo.add_audit_log(
                    rental_record_id=rental.id,
                    action=RentalAuditAction.HANDED_OVER.value,
                    previous_status=RentalStatus.RESERVED.value,
                    new_status=RentalStatus.HANDED_OVER.value,
                    truck_id=truck.id,
                    truck_plate=truck.plate_number,
                    start_time=rental.reserved_start_time,
                    end_time=rental.reserved_end_time,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    reason=None,
                    change_summary=(
                        f"Xác nhận bàn giao xe {truck.plate_number} lúc {self._format_hcm(actual_utc)} "
                        f"cho {payload.receiver_name}; ODO giao: {payload.odometer_km} km; "
                        f"đính kèm {len(saved_evidence_rows)} tệp bằng chứng."
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
            except (BusinessRuleViolationError, ConflictError, ScheduleConflictError):
                for p in written_disk_paths:
                    if os.path.exists(p):
                        os.remove(p)
                raise
            except Exception as exc:
                self.db.rollback()
                for p in written_disk_paths:
                    if os.path.exists(p):
                        os.remove(p)
                logger.error(
                    "Atomic handover failed for %s: %s",
                    rental.rental_code,
                    exc,
                    exc_info=True,
                )
                raise

        self.db.expire_all()
        return self.get_rental_detail(rental.rental_code, actor_role=actor_role)



    def add_handover_note(
        self,
        rental_code: str,
        payload: RentalHandoverNoteCreateRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> RentalDetail:
        """
        RNT-03: Append-only addendum note onto an already confirmed handover protocol.
        Original handover fields remain strictly immutable.
        """
        self._assert_dsp_write(actor_role)
        now_utc = self._now_utc()

        with _RESERVATION_LOCK:
            self.db.expire_all()
            rental = self.rental_repo.get_by_rental_code(rental_code)
            if rental is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy hồ sơ thuê xe '{rental_code.strip().upper()}'."
                )
            if rental.status not in {RentalStatus.HANDED_OVER.value, RentalStatus.RETURNED.value}:
                raise BusinessRuleViolationError(
                    f"Chỉ được thêm ghi chú bổ sung khi biên bản bàn giao đã xác nhận và chưa chốt hoàn tất (hiện tại: {rental.status})."
                )
            self.rental_repo.add_handover_note(
                rental_record_id=rental.id,
                stage=RentalNoteStage.HANDOVER.value,
                note=payload.note,
                author_user_id=actor_user_id,
                author_username=actor_username,
                created_at=now_utc,
            )
            self.db.commit()

        self.db.expire_all()
        return self.get_rental_detail(rental.rental_code, actor_role=actor_role)



    def get_evidence_download_info(
        self,
        rental_code: str,
        evidence_id: int,
        *,
        actor_role: Optional[str],
    ) -> Tuple[str, str, str]:
        """Verify RBAC & identity-copy retention policy before serving evidence file."""
        self._assert_read_access(actor_role)
        rental = self.rental_repo.get_by_rental_code(rental_code)
        if rental is None:
            raise EntityNotFoundError(
                f"Không tìm thấy hồ sơ thuê xe '{rental_code.strip().upper()}'."
            )
        ev = self.rental_repo.get_evidence_by_id(evidence_id)
        if ev is None or ev.rental_record_id != rental.id:
            raise EntityNotFoundError("Tệp bằng chứng bàn giao không tồn tại.")

        if ev.is_identity_copy:
            if actor_role not in {UserRole.DSP.value, UserRole.MGR.value}:
                raise PermissionDeniedError(
                    "Chỉ DSP hoặc MGR có thẩm quyền mới được tải tài liệu xác minh định danh."
                )
            if ev.retention_expires_at and self._now_utc() > ev.retention_expires_at:
                raise BusinessRuleViolationError(
                    "Tài liệu xác minh định danh đã hết thời hạn lưu trữ được phê duyệt."
                )

        full_path = os.path.join("src", "static", ev.file_path)
        if not os.path.exists(full_path):
            full_path = ev.file_path
            if not os.path.exists(full_path):
                raise EntityNotFoundError("Tệp vật lý không tồn tại trên hệ thống lưu trữ.")
        return full_path, ev.file_name, ev.mime_type

    def confirm_return(
        self,
        rental_code: str,
        payload: RentalReturnRequest,
        files: List[UploadedRentalFile],
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> RentalDetail:
        """
        RNT-04: Compare returned vehicle against RNT-03 handover protocol, persist RETURN evidences
        without overwriting handover fields, release ResourceBooking at actual_return_at, compute
        late duration without automatic fines, and optionally transition truck to MAINTENANCE (TRN-01)
        when no future bookings exist.
        """
        self._assert_dsp_write(actor_role)

        has_any_named_file = any(
            bool((uf.filename or "").strip()) or len(uf.content or b"") > 0 for uf in (files or [])
        )
        validated_files: Optional[List[Tuple[str, str, str, bytes, bool]]] = None
        if has_any_named_file:
            non_id_files = [
                UploadedRentalFile(
                    filename=uf.filename,
                    content=uf.content,
                    content_type=uf.content_type,
                    is_identity_copy=False,
                )
                for uf in (files or [])
            ]
            validated_files = self._validate_handover_files(
                non_id_files,
                identity_verification_required=False,
            )

        actual_utc = self._to_utc_naive(payload.actual_return_at)
        now_utc = self._now_utc()
        if actual_utc > now_utc + timedelta(seconds=60):
            raise BusinessRuleViolationError(
                "Thời điểm trả xe thực tế không được nằm ở tương lai (Asia/Ho_Chi_Minh)."
            )

        written_disk_paths: List[str] = []
        truck_id_for_maint: Optional[int] = None

        with _RESERVATION_LOCK:
            self.db.expire_all()
            rental = self.rental_repo.get_by_rental_code(rental_code)
            if rental is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy hồ sơ thuê xe '{rental_code.strip().upper()}'."
                )

            if (
                rental.status in {RentalStatus.RETURNED.value, RentalStatus.COMPLETED.value}
                and payload.idempotency_key
                and rental.return_idempotency_key == payload.idempotency_key
            ):
                return self.get_rental_detail(
                    rental.rental_code,
                    actor_role=actor_role,
                    idempotent_replay=True,
                )

            order = self.rental_repo.get_linked_order(rental.id)
            eligible, block_reason = self._evaluate_return_eligibility(rental, order)
            if not eligible:
                raise BusinessRuleViolationError(
                    block_reason or "Hồ sơ thuê không đủ điều kiện ghi nhận trả xe."
                )

            if rental.version != payload.version:
                raise ConflictError(
                    f"Hồ sơ thuê {rental.rental_code} vừa được cập nhật ở phiên khác, vui lòng tải lại trang."
                )

            if rental.actual_handover_at is not None and actual_utc < rental.actual_handover_at:
                raise BusinessRuleViolationError(
                    "Thời điểm trả xe thực tế không được sớm hơn thời điểm bàn giao xe "
                    f"({self._format_hcm(rental.actual_handover_at)})."
                )

            if (
                rental.handover_odometer_km is not None
                and payload.return_odometer_km < rental.handover_odometer_km
            ):
                raise BusinessRuleViolationError(
                    f"Số kilomet trả xe ({payload.return_odometer_km} km) không được nhỏ hơn "
                    f"số kilomet lúc giao xe ({rental.handover_odometer_km} km)."
                )

            if validated_files is None:
                validated_files = self._validate_handover_files(
                    files,
                    identity_verification_required=False,
                )

            late_mins = 0
            if rental.reserved_end_time and actual_utc > rental.reserved_end_time:
                late_mins = max(
                    1,
                    int((actual_utc - rental.reserved_end_time).total_seconds() // 60),
                )

            truck_id_for_maint = rental.assigned_truck_id
            truck_plate = rental.assigned_truck.plate_number if rental.assigned_truck else "-"
            dist_km = (
                payload.return_odometer_km - rental.handover_odometer_km
                if rental.handover_odometer_km is not None
                else 0
            )

            target_dir = os.path.join(RENTAL_EVIDENCE_DIR, rental.rental_code)
            os.makedirs(target_dir, exist_ok=True)
            saved_evidence_rows: List[Tuple[str, str, int, str]] = []
            try:
                for safe_orig, stored_name, canonical_mime, raw, _ in validated_files:
                    disk_path = os.path.join(target_dir, stored_name)
                    with open(disk_path, "wb") as fp:
                        fp.write(raw)
                    written_disk_paths.append(disk_path)
                    rel_path = os.path.join(
                        "uploads", "rental_evidence", rental.rental_code, stored_name
                    ).replace("\\", "/")
                    saved_evidence_rows.append((rel_path, safe_orig, len(raw), canonical_mime))

                updated = self.rental_repo.confirm_return_with_version_lock(
                    rental_id=rental.id,
                    expected_version=payload.version,
                    actual_return_at=actual_utc,
                    return_recorded_at=now_utc,
                    return_by_user_id=actor_user_id,
                    return_by_username=actor_username,
                    return_person_name=payload.return_person_name,
                    return_person_phone=payload.return_person_phone,
                    return_odometer_km=payload.return_odometer_km,
                    return_body_condition=payload.return_body_condition,
                    return_fuel_level=payload.return_fuel_level,
                    return_accessories=payload.return_accessories,
                    return_needs_maintenance=payload.needs_maintenance,
                    return_maintenance_note=payload.maintenance_note,
                    late_minutes=late_mins,
                    return_idempotency_key=payload.idempotency_key,
                )
                if not updated:
                    self.db.rollback()
                    raise ConflictError(
                        f"Xung đột đồng thời khi ghi nhận trả xe cho {rental.rental_code}, vui lòng tải lại."
                    )

                self.booking_repo.complete_rental_bookings_inline(
                    reference_code=rental.rental_code,
                    service_type=ServiceType.RENTAL.value,
                    completed_time=actual_utc,
                    now_utc=now_utc,
                )
                self.rental_repo.sync_order_operational_status(
                    rental_record_id=rental.id,
                    operational_status=RentalStatus.RETURNED.value,
                )

                for rel_path, safe_orig, size_bytes, canonical_mime in saved_evidence_rows:
                    self.rental_repo.add_evidence(
                        rental_record_id=rental.id,
                        stage=RentalEvidenceStage.RETURN.value,
                        file_path=rel_path,
                        file_name=safe_orig,
                        file_size_bytes=size_bytes,
                        mime_type=canonical_mime,
                        is_identity_copy=False,
                        retention_expires_at=None,
                        uploaded_by_user_id=actor_user_id,
                        uploaded_by_username=actor_username,
                        created_at=now_utc,
                    )

                late_summary = (
                    f"; trả muộn {self._format_duration_minutes(late_mins)} (không tự phạt)"
                    if late_mins > 0
                    else ""
                )
                self.rental_repo.add_audit_log(
                    rental_record_id=rental.id,
                    action=RentalAuditAction.RETURNED.value,
                    previous_status=RentalStatus.HANDED_OVER.value,
                    new_status=RentalStatus.RETURNED.value,
                    truck_id=truck_id_for_maint,
                    truck_plate=truck_plate,
                    start_time=rental.actual_handover_at or rental.reserved_start_time,
                    end_time=actual_utc,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    reason=payload.maintenance_note,
                    change_summary=(
                        f"Ghi nhận trả xe {truck_plate} lúc {self._format_hcm(actual_utc)} "
                        f"bởi {payload.return_person_name}; ODO trả: {payload.return_odometer_km} km "
                        f"(chạy {dist_km} km){late_summary}; đính kèm {len(saved_evidence_rows)} bằng chứng."
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
            except (BusinessRuleViolationError, ConflictError):
                for p in written_disk_paths:
                    if os.path.exists(p):
                        os.remove(p)
                raise
            except Exception as exc:
                self.db.rollback()
                for p in written_disk_paths:
                    if os.path.exists(p):
                        os.remove(p)
                logger.error(
                    "Atomic vehicle return failed for %s: %s",
                    rental.rental_code,
                    exc,
                    exc_info=True,
                )
                raise

        maint_applied = False
        maint_block_reason: Optional[str] = None
        maint_conflicts: List[dict] = []
        if payload.needs_maintenance and truck_id_for_maint is not None:
            try:
                TruckService(self.truck_repo, self.booking_repo).change_truck_status(
                    truck_id_for_maint,
                    TruckStatus.MAINTENANCE,
                    reason=payload.maintenance_note or f"Cần kiểm tra/sửa chữa sau trả xe {rental_code.strip().upper()}",
                )
                maint_applied = True
            except ScheduleConflictError as exc:
                maint_block_reason = (
                    f"{exc.message} Hồ sơ thuê đã chuyển RETURNED và giải phóng kỳ vừa trả; "
                    "vui lòng xử lý lịch tương lai qua TRN-01 / RNT-02 trước khi chuyển xe sang MAINTENANCE."
                )
                maint_conflicts = list(exc.conflicting_bookings or [])
                logger.warning(
                    "Post-return MAINTENANCE skipped for rental %s / truck %s: %s",
                    rental_code,
                    truck_id_for_maint,
                    exc.message,
                )

        self.db.expire_all()
        fresh_rental = self.rental_repo.get_by_rental_code(rental_code)
        fresh_order = self.rental_repo.get_linked_order(fresh_rental.id)
        return self._to_detail(
            fresh_rental,
            fresh_order,
            actor_role=actor_role,
            maintenance_applied=maint_applied,
            maintenance_block_reason=maint_block_reason,
            maintenance_conflicting_bookings=maint_conflicts,
        )

    def add_return_note(
        self,
        rental_code: str,
        payload: RentalReturnNoteCreateRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> RentalDetail:
        """
        RNT-04: Append-only addendum note onto a confirmed RETURNED protocol (before COMPLETED).
        """
        self._assert_dsp_write(actor_role)
        now_utc = self._now_utc()

        with _RESERVATION_LOCK:
            self.db.expire_all()
            rental = self.rental_repo.get_by_rental_code(rental_code)
            if rental is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy hồ sơ thuê xe '{rental_code.strip().upper()}'."
                )
            if rental.status != RentalStatus.RETURNED.value:
                raise BusinessRuleViolationError(
                    f"Chỉ được thêm ghi chú bổ sung nhận lại khi hồ sơ ở trạng thái RETURNED (hiện tại: {rental.status})."
                )
            self.rental_repo.add_handover_note(
                rental_record_id=rental.id,
                stage=RentalNoteStage.RETURN.value,
                note=payload.note,
                author_user_id=actor_user_id,
                author_username=actor_username,
                created_at=now_utc,
            )
            self.db.commit()

        self.db.expire_all()
        return self.get_rental_detail(rental.rental_code, actor_role=actor_role)

    def confirm_completion(
        self,
        rental_code: str,
        payload: RentalCompleteRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> RentalDetail:
        """
        RNT-05: Atomically finalize a RETURNED rental record to COMPLETED once both handover & return
        protocols exist and zero SAL-08 PENDING surcharges remain. Syncs ServiceOrder.status=COMPLETED
        without altering actual collected amount or forcing payment_status=PAID.
        """
        self._assert_dsp_write(actor_role)
        now_utc = self._now_utc()

        with _RESERVATION_LOCK:
            self.db.expire_all()
            rental = self.rental_repo.get_by_rental_code(rental_code)
            if rental is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy hồ sơ thuê xe '{rental_code.strip().upper()}'."
                )

            order = self.rental_repo.get_linked_order(rental.id)
            if (
                payload.idempotency_key
                and rental.status == RentalStatus.COMPLETED.value
                and rental.completion_idempotency_key == payload.idempotency_key
            ):
                logger.info(
                    "RNT-05 idempotent completion replay for %s (key=%s)",
                    rental.rental_code,
                    payload.idempotency_key,
                )
                return self._to_detail(
                    rental,
                    order,
                    actor_role=actor_role,
                    idempotent_replay=True,
                )

            eligible, block_reason = self._evaluate_completion_eligibility(rental, order)
            if not eligible:
                if order is not None and rental.status == RentalStatus.RETURNED.value:
                    from src.services.surcharge_service import SurchargeService

                    SurchargeService(self.db).assert_no_pending_surcharges_for_order(
                        order.id, order.order_code
                    )
                raise BusinessRuleViolationError(
                    block_reason or "Hồ sơ thuê chưa đủ điều kiện hoàn tất (RNT-05)."
                )

            if rental.version != payload.version:
                raise ConflictError(
                    "Hồ sơ thuê đã được cập nhật bởi thao tác khác. Vui lòng tải lại trang trước khi hoàn tất."
                )

            try:
                updated = self.rental_repo.confirm_completion_with_version_lock(
                    rental_id=rental.id,
                    expected_version=payload.version,
                    completed_at=now_utc,
                    completed_by_user_id=actor_user_id,
                    completed_by_username=actor_username,
                    completion_note=payload.completion_note,
                    completion_idempotency_key=payload.idempotency_key,
                )
                if not updated:
                    raise ConflictError(
                        "Xung đột đồng thời khi hoàn tất hồ sơ thuê. Vui lòng tải lại để kiểm tra trạng thái."
                    )

                self.rental_repo.sync_order_completed(rental_record_id=rental.id)
                truck_plate = rental.assigned_truck.plate_number if rental.assigned_truck else "-"
                summary_text = (
                    f"Hoàn tất hồ sơ thuê xe {truck_plate} (RETURNED -> COMPLETED); "
                    f"đồng bộ đơn dịch vụ {order.order_code} sang COMPLETED và giữ nguyên số dư thanh toán thực tế."
                )
                self.rental_repo.add_audit_log(
                    rental_record_id=rental.id,
                    action=RentalAuditAction.COMPLETED.value,
                    previous_status=RentalStatus.RETURNED.value,
                    new_status=RentalStatus.COMPLETED.value,
                    truck_id=rental.assigned_truck_id,
                    truck_plate=rental.assigned_truck.plate_number if rental.assigned_truck else None,
                    start_time=rental.actual_handover_at,
                    end_time=rental.actual_return_at,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    reason=payload.completion_note or "Hoàn tất hồ sơ thuê xe (RNT-05)",
                    change_summary=summary_text,
                    created_at=now_utc,
                )
                self.db.commit()
                self.db.expire_all()
                fresh = self.rental_repo.get_by_rental_code(rental_code)
                fresh_order = self.rental_repo.get_linked_order(fresh.id)
                return self._to_detail(
                    fresh,
                    fresh_order,
                    actor_role=actor_role,
                )
            except Exception as exc:
                self.db.rollback()
                logger.error(
                    "Atomic completion failed for rental %s: %s",
                    rental.rental_code,
                    exc,
                    exc_info=True,
                )
                raise

    def _to_completion_exception_item(
        self,
        ex: RentalCompletionException,
        rental_code: str,
        *,
        actor_role: Optional[str],
    ) -> RentalCompletionExceptionItem:
        dl_url = (
            f"/api/v1/rentals/{rental_code}/completion-exceptions/{ex.exception_code}/evidence"
            if ex.evidence_stored_name
            else None
        )
        return RentalCompletionExceptionItem(
            id=ex.id,
            exception_code=ex.exception_code,
            category=ex.category,
            title=ex.title,
            description=ex.description,
            proposed_resolution=ex.proposed_resolution,
            reference_amount_vnd=ex.reference_amount_vnd,
            status=ex.status,
            evidence_original_name=ex.evidence_original_name,
            evidence_size_bytes=ex.evidence_size_bytes,
            download_url=dl_url,
            requested_by_username=ex.requested_by_username,
            requested_by_role=ex.requested_by_role,
            requested_at_display=self._format_hcm(ex.requested_at) or "",
            reviewed_by_username=ex.reviewed_by_username,
            review_notes=ex.review_notes,
            reviewed_at_display=self._format_hcm(ex.reviewed_at) if ex.reviewed_at else None,
            version=int(ex.version),
            can_review=(actor_role == UserRole.MGR.value and ex.status == "PENDING"),
        )

    @staticmethod
    def _generate_exception_code(now_utc: datetime) -> str:
        return f"RCE-{now_utc.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"

    def create_completion_exception(
        self,
        rental_code: str,
        payload: RentalCompletionExceptionCreateRequest,
        *,
        evidence_file: Optional[UploadedRentalFile],
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> RentalCompletionExceptionItem:
        """
        RNT-05: Create a post-COMPLETED exception amendment (DSP or SAL only) without reopening
        the rental or editing handover/return protocols. Requires MGR approval separately.
        """
        if actor_role not in {UserRole.DSP.value, UserRole.SAL.value}:
            raise PermissionDeniedError(
                "Chỉ điều phối viên (DSP) hoặc kinh doanh (SAL) được phép lập chứng từ bổ sung ngoại lệ (NFR-01)."
            )

        validated_file: Optional[Tuple[str, str, str, bytes]] = None
        if evidence_file is not None and (
            bool((evidence_file.filename or "").strip()) or len(evidence_file.content or b"") > 0
        ):
            safe_orig, stored_name, canonical_mime, raw, _ = self._validate_handover_files(
                [evidence_file], identity_verification_required=False
            )[0]
            validated_file = (safe_orig, stored_name, canonical_mime, raw)

        now_utc = self._now_utc()
        disk_path: Optional[str] = None

        with _RESERVATION_LOCK:
            self.db.expire_all()
            rental = self.rental_repo.get_by_rental_code(rental_code)
            if rental is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy hồ sơ thuê xe '{rental_code.strip().upper()}'."
                )

            if rental.status != RentalStatus.COMPLETED.value:
                raise BusinessRuleViolationError(
                    f"Chỉ được lập chứng từ bổ sung ngoại lệ khi hồ sơ đã hoàn tất COMPLETED (hiện tại: {rental.status})."
                )

            if payload.idempotency_key:
                existing = self.rental_repo.get_exception_by_idempotency_key(
                    rental_record_id=rental.id,
                    idempotency_key=payload.idempotency_key,
                )
                if existing is not None:
                    return self._to_completion_exception_item(
                        existing, rental.rental_code, actor_role=actor_role
                    )

            rel_path: Optional[str] = None
            orig_name: Optional[str] = None
            mime_type: Optional[str] = None
            size_bytes: Optional[int] = None

            try:
                if validated_file is not None:
                    orig_name, stored_name, mime_type, raw = validated_file
                    size_bytes = len(raw)
                    target_dir = os.path.join(RENTAL_EVIDENCE_DIR, rental.rental_code)
                    os.makedirs(target_dir, exist_ok=True)
                    disk_path = os.path.join(target_dir, stored_name)
                    with open(disk_path, "wb") as fp:
                        fp.write(raw)
                    rel_path = os.path.join(
                        "uploads", "rental_evidence", rental.rental_code, stored_name
                    ).replace("\\", "/")

                exc_code = self._generate_exception_code(now_utc)
                entry = self.rental_repo.create_completion_exception(
                    exception_code=exc_code,
                    rental_record_id=rental.id,
                    category=payload.category,
                    title=payload.title,
                    description=payload.description,
                    proposed_resolution=payload.proposed_resolution,
                    reference_amount_vnd=payload.reference_amount_vnd,
                    evidence_original_name=orig_name,
                    evidence_stored_name=rel_path,
                    evidence_content_type=mime_type,
                    evidence_size_bytes=size_bytes,
                    requested_by_user_id=actor_user_id,
                    requested_by_username=actor_username,
                    requested_by_role=actor_role,
                    requested_at=now_utc,
                    idempotency_key=payload.idempotency_key,
                )
                self.rental_repo.add_exception_audit_log(
                    exception_id=entry.id,
                    rental_record_id=rental.id,
                    action=CompletionExceptionAuditAction.EXCEPTION_CREATED.value,
                    previous_status=None,
                    new_status="PENDING",
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    actor_role=actor_role,
                    notes=f"[{payload.category}] {payload.title}",
                    created_at=now_utc,
                )
                self.db.commit()
                self.db.refresh(entry)
                return self._to_completion_exception_item(
                    entry, rental.rental_code, actor_role=actor_role
                )
            except Exception as exc:
                self.db.rollback()
                if disk_path and os.path.exists(disk_path):
                    os.remove(disk_path)
                logger.error(
                    "Failed creating completion exception for %s: %s",
                    rental.rental_code,
                    exc,
                    exc_info=True,
                )
                raise

    def review_completion_exception(
        self,
        rental_code: str,
        exception_code: str,
        payload: RentalCompletionExceptionReviewRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> RentalCompletionExceptionItem:
        """
        RNT-05: MGR-only decision (APPROVED / REJECTED) for post-COMPLETED exception amendment.
        Preserves COMPLETED status and original protocols immutably with BR-17 audit trail.
        """
        if actor_role != UserRole.MGR.value:
            raise PermissionDeniedError(
                "Chỉ Quản lý vận hành (MGR) mới được phép phê duyệt hoặc từ chối xử lý ngoại lệ sau hoàn tất (NFR-01)."
            )

        now_utc = self._now_utc()
        with _RESERVATION_LOCK:
            self.db.expire_all()
            rental = self.rental_repo.get_by_rental_code(rental_code)
            if rental is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy hồ sơ thuê xe '{rental_code.strip().upper()}'."
                )
            entry = self.rental_repo.get_exception_by_code(
                rental_record_id=rental.id, exception_code=exception_code
            )
            if entry is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy chứng từ bổ sung '{exception_code.strip().upper()}'."
                )
            if entry.status != "PENDING":
                raise BusinessRuleViolationError(
                    f"Chứng từ bổ sung {entry.exception_code} đã được quyết định ({entry.status}) và khóa bất biến."
                )
            if entry.version != payload.version:
                raise ConflictError(
                    "Chứng từ bổ sung vừa được xử lý ở phiên khác, vui lòng tải lại."
                )

            try:
                updated = self.rental_repo.review_exception_with_version_lock(
                    exception_id=entry.id,
                    expected_version=payload.version,
                    decision=payload.decision,
                    review_notes=payload.review_notes,
                    reviewed_by_user_id=actor_user_id,
                    reviewed_by_username=actor_username,
                    reviewed_at=now_utc,
                )
                if not updated:
                    raise ConflictError(
                        "Xung đột đồng thời khi phê duyệt chứng từ bổ sung ngoại lệ."
                    )

                audit_action = (
                    CompletionExceptionAuditAction.EXCEPTION_APPROVED.value
                    if payload.decision == "APPROVED"
                    else CompletionExceptionAuditAction.EXCEPTION_REJECTED.value
                )
                self.rental_repo.add_exception_audit_log(
                    exception_id=entry.id,
                    rental_record_id=rental.id,
                    action=audit_action,
                    previous_status="PENDING",
                    new_status=payload.decision,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    actor_role=actor_role,
                    notes=payload.review_notes,
                    created_at=now_utc,
                )
                self.db.commit()
                self.db.refresh(entry)
                return self._to_completion_exception_item(
                    entry, rental.rental_code, actor_role=actor_role
                )
            except Exception as exc:
                self.db.rollback()
                logger.error(
                    "Failed reviewing completion exception %s: %s",
                    entry.exception_code,
                    exc,
                    exc_info=True,
                )
                raise

    def get_completion_exception_evidence_file(
        self,
        rental_code: str,
        exception_code: str,
        *,
        actor_role: Optional[str],
    ) -> Tuple[str, str, str]:
        """Verify read access (DSP/SAL/MGR) and resolve uploaded exception evidence file."""
        self._assert_read_access(actor_role)
        rental = self.rental_repo.get_by_rental_code(rental_code)
        if rental is None:
            raise EntityNotFoundError(
                f"Không tìm thấy hồ sơ thuê xe '{rental_code.strip().upper()}'."
            )
        entry = self.rental_repo.get_exception_by_code(
            rental_record_id=rental.id, exception_code=exception_code
        )
        if entry is None or not entry.evidence_stored_name:
            raise EntityNotFoundError("Chứng từ bổ sung không có tệp bằng chứng đính kèm.")

        full_path = os.path.join("src", "static", entry.evidence_stored_name)
        if not os.path.exists(full_path):
            full_path = entry.evidence_stored_name
            if not os.path.exists(full_path):
                raise EntityNotFoundError("Tệp bằng chứng vật lý không tồn tại.")
        return (
            full_path,
            entry.evidence_original_name or os.path.basename(full_path),
            entry.evidence_content_type or "application/octet-stream",
        )




