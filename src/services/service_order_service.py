from datetime import date, datetime, timezone
from decimal import Decimal
import json
import os
import secrets
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.core.logging import get_logger
from src.core.security import PermissionDeniedError
from src.models.customer import CustomerStatus
from src.models.order_snapshot import OrderCustomerSnapshot
from src.models.order_surcharge import SurchargeStatus
from src.models.public_content import PublicServiceCode
from src.models.quote import Quote, QuoteStatus
from src.models.quote_audit import QuoteAuditAction
from src.models.rental_record import RentalRecord, RentalStatus
from src.models.service_order import (
    ServiceOrder,
    ServiceOrderAuditAction,
    ServiceOrderLine,
    ServiceOrderStatus,
)
from src.models.service_request import ServiceRequest, ServiceRequestStatus
from src.models.service_request_audit import ServiceRequestAuditAction
from src.models.trip import Trip, TripStatus
from src.models.trip_event import TripEventType
from src.models.trip_issue import IssueStatus
from src.models.user import UserRole
from src.models.warehouse_lot import WarehouseLot, WarehouseLotLine, WarehouseLotStatus
from src.repositories.quote_repo import QuoteRepository
from src.repositories.service_order_repo import ServiceOrderRepository
from src.repositories.service_request_audit_repo import ServiceRequestAuditRepository
from src.repositories.service_request_repo import ServiceRequestRepository
from src.schemas.service_order import (
    OrderAssignmentSummary,
    OrderFinancialSummary,
    OrderMilestoneItem,
    ServiceOrderAuditItem,
    ServiceOrderContactNoteItem,
    ServiceOrderDetail,
    ServiceOrderLineItem,
    ServiceOrderSummaryItem,
)
from src.services.customer_service import ConcurrencyConflictError
from src.services.quote_service import TAX_NOTICE, QuoteService
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.service_request_service import ServiceRequestService

logger = get_logger("service_order_service")
HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
ALLOWED_COUNTING_UNITS = {"PALLET", "CARTON", "CRATE", "BAG", "DRUM", "UNIT", "PIECE"}
CHANGE_POLICY_NOTICE = (
    "Theo POL-SAL-002: Việc đổi xe, tài xế hoặc dời lịch trước khi vận hành bắt đầu do Điều phối viên (DSP) "
    "thực hiện ở phân hệ vận hành và kiểm tra xung đột lịch. SAL được phép cập nhật ghi chú liên hệ chăm sóc khách hàng, "
    "nhưng không được tự sửa trạng thái vận hành, giá chốt, phạm vi hoặc khoản thu; nếu đổi phạm vi/loại dịch vụ/giá chốt "
    "cần xử lý đơn cũ hợp lệ và tạo yêu cầu dịch vụ mới liên kết."
)
_FORBIDDEN_UPDATE_KEYS = frozenset(
    {
        "status",
        "operational_status",
        "locked_amount_vnd",
        "approved_surcharges_vnd",
        "total_receivable_vnd",
        "collected_amount_vnd",
        "remaining_amount_vnd",
        "payment_status",
        "payment_due_date",
        "scope_summary",
        "conditions",
        "service_type",
        "assigned_truck_id",
        "assigned_driver_id",
        "linked_trip_id",
        "linked_rental_id",
        "linked_warehouse_lot_id",
        "lines",
    }
)
_TRIP_MILESTONE_TITLES = {
    TripEventType.PICKUP_CONFIRMED.value: ("PICKUP_CONFIRMED", "Đã nhận hàng", False),
    TripEventType.DEPARTURE_CONFIRMED.value: ("DEPARTURE_CONFIRMED", "Đã xuất phát vận chuyển", False),
    TripEventType.DELIVERY_CONFIRMED.value: ("DELIVERY_CONFIRMED", "Đã giao hàng thành công", False),
    TripEventType.DELIVERY_FAILED.value: ("DELIVERY_FAILED", "Giao hàng chưa thành công", True),
    TripEventType.TRIP_COMPLETED.value: ("TRIP_COMPLETED", "Hoàn thành chuyến vận tải", False),
    TripEventType.ISSUE_LOGGED.value: ("ISSUE_LOGGED", "Phát sinh sự cố vận hành", True),
    TripEventType.ISSUE_RESOLVED.value: ("ISSUE_RESOLVED", "Đã xử lý khắc phục sự cố", False),
    TripEventType.SCHEDULE_DELAYED.value: ("SCHEDULE_DELAYED", "Cập nhật điều chỉnh / trễ lịch", True),
}


class ServiceOrderService:
    """
    Business logic for SAL-06 Confirmed Service Order Creation, Tracking, and RBAC (NFR-01, NFR-05, BR-05).
    """

    def __init__(self, db: Session):
        self.db = db
        self.order_repo = ServiceOrderRepository(db)
        self.quote_repo = QuoteRepository(db)
        self.req_repo = ServiceRequestRepository(db)
        self.req_audit_repo = ServiceRequestAuditRepository(db)
        self.quote_service = QuoteService(db)
        self.intake_service = ServiceRequestIntakeService(db)

    @staticmethod
    def _assert_sal_write(actor_role: Optional[str]) -> None:
        if actor_role is not None and actor_role != UserRole.SAL.value:
            raise PermissionDeniedError(
                "Chỉ nhân viên kinh doanh (SAL) mới có quyền xác nhận báo giá và tạo đơn dịch vụ (NFR-01)."
            )

    @staticmethod
    def _assert_read_access(actor_role: Optional[str]) -> None:
        if actor_role is not None and actor_role not in {UserRole.SAL.value, UserRole.MGR.value}:
            raise PermissionDeniedError(
                "Bạn không có quyền truy cập thông tin đơn dịch vụ thương mại (NFR-01)."
            )

    def _generate_unique_code(self, prefix: str, exists_fn) -> str:
        date_part = self.quote_service._now_hcm().strftime("%Y%m%d")
        for _ in range(10):
            code = f"{prefix}-{date_part}-{secrets.token_hex(3).upper()}"
            if not exists_fn(code):
                return code
        return f"{prefix}-{date_part}-{secrets.token_hex(4).upper()}"

    @staticmethod
    def _parse_iso_to_utc_naive(raw_val: Any, label: str) -> datetime:
        text = str(raw_val or "").strip()
        if not text:
            raise BusinessRuleViolationError(f"Thiếu thông tin '{label}' để khởi tạo bản ghi vận hành.")
        dt: Optional[datetime] = None
        try:
            dt = datetime.fromisoformat(text.replace(" ", "T"))
        except ValueError:
            for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y"):
                try:
                    dt = datetime.strptime(text, fmt)
                    break
                except ValueError:
                    continue
        if dt is None:
            raise BusinessRuleViolationError(f"Định dạng ngày giờ của '{label}' không hợp lệ.")
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=HCM_TZ)
        return dt.astimezone(timezone.utc).replace(tzinfo=None)

    @staticmethod
    def _operational_record_code(order: ServiceOrder) -> str:
        if order.trip is not None:
            return order.trip.reference_code
        if order.rental_record is not None:
            return order.rental_record.rental_code
        if order.warehouse_lot is not None:
            return order.warehouse_lot.lot_code
        return ""

    @staticmethod
    def assert_no_forbidden_update_fields(payload_keys: Any) -> None:
        """Reject any attempt by SAL to mutate operational state, assignments, locked pricing, or collections."""
        keys = set(payload_keys.keys()) if isinstance(payload_keys, dict) else set(payload_keys)
        forbidden_hit = sorted(keys & _FORBIDDEN_UPDATE_KEYS)
        if forbidden_hit:
            raise BusinessRuleViolationError(
                "SAL chỉ được cập nhật ghi chú liên hệ; không được tự ý thay đổi "
                f"{', '.join(forbidden_hit)} (SAL-07 / POL-SAL-002)."
            )

    @staticmethod
    def _to_utc_naive(dt: Optional[datetime]) -> datetime:
        if dt is None:
            return datetime.min
        if dt.tzinfo is None:
            return dt
        return dt.astimezone(timezone.utc).replace(tzinfo=None)

    def _derive_live_tracking(
        self, order: ServiceOrder
    ) -> Tuple[str, OrderAssignmentSummary, List[OrderMilestoneItem]]:
        """Derive live general status separated from detailed operational status, assignments & milestones (SRS 4.2)."""
        op_code = self._operational_record_code(order)
        events: List[Tuple[datetime, int, OrderMilestoneItem]] = []
        seq = 0
        confirmed_utc = self._to_utc_naive(order.confirmed_at)
        events.append(
            (
                confirmed_utc,
                seq,
                OrderMilestoneItem(
                    stage_code="ORDER_CONFIRMED",
                    title="Xác nhận đơn dịch vụ & khởi tạo vận hành",
                    detail=f"Đơn {order.order_code} chốt từ báo giá {order.locked_quote_code} -> {op_code}.",
                    actor_or_source=order.confirmed_by_username,
                    occurred_at_display=self.quote_service._format_hcm(order.confirmed_at),
                    is_issue_or_delay=False,
                ),
            )
        )
        seq += 1

        if order.trip is not None:
            trip = order.trip
            op_status = trip.status
            if order.status == ServiceOrderStatus.CANCELLED.value or trip.status == TripStatus.CANCELLED.value:
                live_status = ServiceOrderStatus.CANCELLED.value
            elif trip.status == TripStatus.COMPLETED.value:
                live_status = ServiceOrderStatus.COMPLETED.value
            elif trip.status in {
                TripStatus.PICKED_UP.value,
                TripStatus.IN_TRANSIT.value,
                TripStatus.DELIVERED.value,
            }:
                live_status = ServiceOrderStatus.IN_PROGRESS.value
            else:
                live_status = order.status

            sched = order.committed_schedule_summary
            if trip.estimated_start_time or trip.estimated_end_time:
                st_str = self.quote_service._format_hcm(trip.estimated_start_time) if trip.estimated_start_time else "?"
                en_str = self.quote_service._format_hcm(trip.estimated_end_time) if trip.estimated_end_time else "?"
                sched = f"{st_str} → {en_str}"

            open_issues = [i for i in (trip.issues or []) if i.status == IssueStatus.OPEN.value]
            assignment = OrderAssignmentSummary(
                operational_record_code=op_code,
                operational_status=op_status,
                assigned_vehicle_plate=trip.truck.plate_number if trip.truck else None,
                assigned_vehicle_type=trip.truck.truck_type if trip.truck else None,
                assigned_driver_code=trip.driver.driver_code if trip.driver else None,
                assigned_driver_name=trip.driver.full_name if trip.driver else None,
                assigned_driver_phone=trip.driver.phone_number if trip.driver else None,
                schedule_summary=sched,
                has_open_issues=bool(open_issues),
                is_delayed=trip.is_delayed,
                open_issues_count=len(open_issues),
            )
            if trip.assigned_truck_id and trip.status == TripStatus.ASSIGNED.value and not (trip.events or []):
                events.append(
                    (
                        self._to_utc_naive(trip.updated_at or trip.created_at),
                        seq,
                        OrderMilestoneItem(
                            stage_code="TRIP_ASSIGNED",
                            title="Đã phân công xe & tài xế thực hiện",
                            detail=(
                                f"Xe {assignment.assigned_vehicle_plate or '-'} • "
                                f"Tài xế {assignment.assigned_driver_name or '-'}"
                            ),
                            actor_or_source="DSP",
                            occurred_at_display=self.quote_service._format_hcm(trip.updated_at or trip.created_at),
                            is_issue_or_delay=False,
                        ),
                    )
                )
                seq += 1

            logged_issue_ev = False
            for ev in trip.events or []:
                if ev.event_type == TripEventType.ISSUE_LOGGED.value:
                    logged_issue_ev = True
                stage_code, title, is_flag = _TRIP_MILESTONE_TITLES.get(
                    ev.event_type,
                    (ev.to_status, f"Cập nhật vận hành ({ev.to_status})", False),
                )
                events.append(
                    (
                        self._to_utc_naive(ev.actual_time),
                        seq,
                        OrderMilestoneItem(
                            stage_code=stage_code,
                            title=title,
                            detail=ev.notes or f"Chuyển trạng thái vận hành {ev.from_status} → {ev.to_status}.",
                            actor_or_source="Vận hành",
                            occurred_at_display=self.quote_service._format_hcm(ev.actual_time),
                            is_issue_or_delay=is_flag,
                        ),
                    )
                )
                seq += 1

            if trip.issues and not logged_issue_ev:
                for iss in trip.issues:
                    events.append(
                        (
                            self._to_utc_naive(iss.occurred_at or iss.created_at),
                            seq,
                            OrderMilestoneItem(
                                stage_code=f"ISSUE_{iss.status}",
                                title=f"Sự cố: {iss.issue_type}",
                                detail=iss.description,
                                actor_or_source=iss.handled_by or "Điều phối",
                                occurred_at_display=self.quote_service._format_hcm(iss.occurred_at or iss.created_at),
                                is_issue_or_delay=(iss.status == IssueStatus.OPEN.value),
                            ),
                        )
                    )
                    seq += 1
        elif order.rental_record is not None:
            rental = order.rental_record
            if order.status == ServiceOrderStatus.CANCELLED.value or rental.status == RentalStatus.CANCELLED.value:
                live_status = ServiceOrderStatus.CANCELLED.value
            elif rental.status == RentalStatus.COMPLETED.value:
                live_status = ServiceOrderStatus.COMPLETED.value
            elif rental.status in {RentalStatus.HANDED_OVER.value, RentalStatus.RETURNED.value}:
                live_status = ServiceOrderStatus.IN_PROGRESS.value
            else:
                live_status = order.status
            assignment = OrderAssignmentSummary(
                operational_record_code=op_code,
                operational_status=rental.status,
                assigned_vehicle_plate=rental.assigned_truck.plate_number if rental.assigned_truck else None,
                assigned_vehicle_type=rental.desired_vehicle_type,
                schedule_summary=(
                    f"{self.quote_service._format_hcm(rental.expected_start_time)} → "
                    f"{self.quote_service._format_hcm(rental.expected_end_time)}"
                ),
            )
        elif order.warehouse_lot is not None:
            lot = order.warehouse_lot
            if order.status == ServiceOrderStatus.CANCELLED.value or lot.status == WarehouseLotStatus.CANCELLED.value:
                live_status = ServiceOrderStatus.CANCELLED.value
            elif lot.status == WarehouseLotStatus.COMPLETED.value:
                live_status = ServiceOrderStatus.COMPLETED.value
            elif lot.status == WarehouseLotStatus.IN_STORAGE.value:
                live_status = ServiceOrderStatus.IN_PROGRESS.value
            else:
                live_status = order.status
            assignment = OrderAssignmentSummary(
                operational_record_code=op_code,
                operational_status=lot.status,
                schedule_summary=(
                    f"{self.quote_service._format_hcm(lot.expected_inbound_time)} → "
                    f"{self.quote_service._format_hcm(lot.expected_outbound_time)}"
                ),
                warehouse_lines=[
                    {
                        "item_description": line.item_description,
                        "counting_unit": line.counting_unit,
                        "planned_quantity": line.planned_quantity,
                        "current_stock_quantity": line.current_stock_quantity,
                    }
                    for line in (lot.lines or [])
                ],
            )
        else:
            live_status = order.status
            assignment = OrderAssignmentSummary(
                operational_record_code=op_code,
                operational_status=order.operational_status,
                schedule_summary=order.committed_schedule_summary,
            )

        events.sort(key=lambda item: (item[0], item[1]))
        return live_status, assignment, [item[2] for item in events]

    def _compute_financial_summary(self, order: ServiceOrder, live_status: str) -> OrderFinancialSummary:
        """Compute exact integer VND receivable, collections, payment_status & overdue flag per BR-13 & SRS 4.3."""
        base_locked = int(order.locked_amount_vnd)
        approved_surcharges = sum(
            int(s.amount_vnd)
            for s in (order.surcharges or [])
            if s.status == SurchargeStatus.APPROVED.value
        )
        collected = int(getattr(order, "collected_amount_vnd", 0) or 0)
        due_display = order.payment_due_date.strftime("%d/%m/%Y")

        if live_status == ServiceOrderStatus.CANCELLED.value:
            return OrderFinancialSummary(
                locked_amount_vnd=base_locked,
                approved_surcharges_vnd=0,
                total_receivable_vnd=0,
                collected_amount_vnd=0,
                remaining_amount_vnd=0,
                payment_status="NOT_APPLICABLE",
                payment_due_date_display=due_display,
                is_payment_overdue=False,
            )

        total_receivable = base_locked + approved_surcharges
        remaining = max(0, total_receivable - collected)
        if collected <= 0:
            payment_status = "UNPAID"
        elif remaining == 0:
            payment_status = "PAID"
        else:
            payment_status = "PARTIALLY_PAID"

        today_hcm = self.quote_service._now_hcm().date()
        is_overdue = bool(today_hcm > order.payment_due_date and remaining > 0)
        return OrderFinancialSummary(
            locked_amount_vnd=base_locked,
            approved_surcharges_vnd=approved_surcharges,
            total_receivable_vnd=total_receivable,
            collected_amount_vnd=collected,
            remaining_amount_vnd=remaining,
            payment_status=payment_status,
            payment_due_date_display=due_display,
            is_payment_overdue=is_overdue,
        )

    def _to_summary(self, order: ServiceOrder) -> ServiceOrderSummaryItem:
        snap = order.customer_snapshot
        req = order.service_request
        live_status, assignment, _ = self._derive_live_tracking(order)
        financial = self._compute_financial_summary(order, live_status)
        return ServiceOrderSummaryItem(
            id=order.id,
            order_code=order.order_code,
            service_type=order.service_type,
            status=live_status,
            operational_status=assignment.operational_status,
            operational_record_code=assignment.operational_record_code,
            request_code=req.request_code if req else "",
            locked_quote_code=order.locked_quote_code,
            locked_quote_version=order.locked_quote_version,
            snapshot_customer_code=snap.snapshot_customer_code if snap else "",
            snapshot_customer_name=snap.snapshot_customer_name if snap else "",
            locked_amount_vnd=int(order.locked_amount_vnd),
            payment_due_date_display=financial.payment_due_date_display,
            confirmed_by_username=order.confirmed_by_username,
            confirmed_at_display=self.quote_service._format_hcm(order.confirmed_at),
            payment_status=financial.payment_status,
            total_receivable_vnd=financial.total_receivable_vnd,
            remaining_amount_vnd=financial.remaining_amount_vnd,
            is_payment_overdue=financial.is_payment_overdue,
            has_open_issues=assignment.has_open_issues,
            is_delayed=assignment.is_delayed,
            assigned_vehicle_plate=assignment.assigned_vehicle_plate,
            assigned_driver_name=assignment.assigned_driver_name,
        )

    def _to_detail(
        self,
        order: ServiceOrder,
        *,
        actor_role: Optional[str] = None,
        idempotent_replay: bool = False,
    ) -> ServiceOrderDetail:
        snap = order.customer_snapshot
        req = order.service_request
        live_status, assignment, milestones = self._derive_live_tracking(order)
        financial = self._compute_financial_summary(order, live_status)
        summary = ServiceOrderSummaryItem(
            id=order.id,
            order_code=order.order_code,
            service_type=order.service_type,
            status=live_status,
            operational_status=assignment.operational_status,
            operational_record_code=assignment.operational_record_code,
            request_code=req.request_code if req else "",
            locked_quote_code=order.locked_quote_code,
            locked_quote_version=order.locked_quote_version,
            snapshot_customer_code=snap.snapshot_customer_code if snap else "",
            snapshot_customer_name=snap.snapshot_customer_name if snap else "",
            locked_amount_vnd=int(order.locked_amount_vnd),
            payment_due_date_display=financial.payment_due_date_display,
            confirmed_by_username=order.confirmed_by_username,
            confirmed_at_display=self.quote_service._format_hcm(order.confirmed_at),
            payment_status=financial.payment_status,
            total_receivable_vnd=financial.total_receivable_vnd,
            remaining_amount_vnd=financial.remaining_amount_vnd,
            is_payment_overdue=financial.is_payment_overdue,
            has_open_issues=assignment.has_open_issues,
            is_delayed=assignment.is_delayed,
            assigned_vehicle_plate=assignment.assigned_vehicle_plate,
            assigned_driver_name=assignment.assigned_driver_name,
        )
        lines = [
            ServiceOrderLineItem(
                id=line.id,
                line_order=line.line_order,
                description=line.description,
                unit=line.unit,
                quantity=(
                    format(line.quantity.normalize(), "f")
                    if isinstance(line.quantity, Decimal)
                    else str(line.quantity)
                ),
                unit_price_vnd=int(line.unit_price_vnd),
                line_amount_vnd=int(line.line_amount_vnd),
                notes=line.notes,
            )
            for line in (order.lines or [])
        ]
        contact_history = [
            ServiceOrderContactNoteItem(
                id=c.id,
                entry_type=c.entry_type,
                contact_channel=c.contact_channel,
                content=c.content,
                reason=c.reason,
                impact_summary=c.impact_summary,
                previous_note_snapshot=c.previous_note_snapshot,
                actual_contact_at_display=self.quote_service._format_hcm(c.actual_contact_at),
                actor_username=c.actor_username,
                created_at_display=self.quote_service._format_hcm(c.created_at),
            )
            for c in (order.contact_history or [])
        ]
        audits = [
            ServiceOrderAuditItem(
                id=a.id,
                action=a.action,
                previous_status=a.previous_status,
                new_status=a.new_status,
                actor_username=a.actor_username,
                reason=a.reason,
                change_summary=a.change_summary,
                created_at_display=self.quote_service._format_hcm(a.created_at),
            )
            for a in (order.audit_logs or [])
        ]
        try:
            service_snapshot = json.loads(order.service_snapshot_json or "{}")
            if not isinstance(service_snapshot, dict):
                service_snapshot = {}
        except ValueError:
            service_snapshot = {}

        if req is not None:
            service_snapshot.setdefault("service_request_id", req.id)

        from src.services.order_cancellation_service import OrderCancellationService
        from src.services.surcharge_service import SurchargeService

        surcharges = [
            SurchargeService.to_item(s, actor_role=actor_role)
            for s in (order.surcharges or [])
        ]
        pending_surcharges_count = sum(
            1 for s in (order.surcharges or []) if s.status == SurchargeStatus.PENDING.value
        )
        can_request_surcharge = (
            live_status in {ServiceOrderStatus.CONFIRMED.value, ServiceOrderStatus.IN_PROGRESS.value}
            and SurchargeService.can_role_propose(actor_role, order.service_type)
        )
        can_dsp_reschedule_hint = assignment.operational_status in {"UNASSIGNED", "ASSIGNED", "RESERVED", "WAITING_RECEIPT"}
        cxl_service = OrderCancellationService(self.db)
        cxl_eligible, cxl_block_reason = cxl_service.evaluate_cancellation_eligibility(order)
        cxl_requests = [
            OrderCancellationService.to_item(r, order_code=order.order_code)
            for r in (order.cancellation_requests or [])
        ]
        return ServiceOrderDetail(
            **summary.model_dump(),
            version=order.version,
            snapshot_contact_name=snap.snapshot_contact_name if snap else "",
            snapshot_phone=snap.snapshot_phone if snap else "",
            snapshot_email=snap.snapshot_email if snap else None,
            snapshot_address=snap.snapshot_address if snap else None,
            scope_summary=order.scope_summary,
            committed_schedule_summary=order.committed_schedule_summary,
            conditions=order.conditions,
            payment_due_date_iso=order.payment_due_date.isoformat(),
            tax_notice=TAX_NOTICE,
            service_snapshot=service_snapshot,
            contact_notes=order.contact_notes,
            contact_updated_by_username=order.contact_updated_by_username,
            contact_updated_at_display=(
                self.quote_service._format_hcm(order.contact_updated_at)
                if order.contact_updated_at
                else None
            ),
            assignment=assignment,
            financial=financial,
            milestones=milestones,
            contact_history=contact_history,
            lines=lines,
            surcharges=surcharges,
            pending_surcharges_count=pending_surcharges_count,
            audit_logs=audits,
            can_update_contact_notes=(actor_role == UserRole.SAL.value),
            can_request_surcharge=can_request_surcharge,
            change_policy_notice=CHANGE_POLICY_NOTICE,
            can_dsp_reschedule_hint=can_dsp_reschedule_hint,
            cancelled_by_username=order.cancelled_by_username,
            cancelled_at_display=(
                self.quote_service._format_hcm(order.cancelled_at)
                if order.cancelled_at
                else None
            ),
            cancellation_reason=order.cancellation_reason,
            cancellation_requests=cxl_requests,
            can_request_cancellation=(cxl_eligible and actor_role == UserRole.SAL.value),
            can_cancel_order=(cxl_eligible and actor_role == UserRole.MGR.value),
            cancellation_block_reason=cxl_block_reason,
            idempotent_replay=idempotent_replay,
        )

    def get_confirmation_context(self, quote_code: str, *, actor_role: Optional[str] = None) -> Dict[str, Any]:
        """Prepare quote, effective request details, and default form values for SAL-06 confirmation view."""
        self._assert_sal_write(actor_role)
        quote_detail = self.quote_service.get_quote_detail(quote_code)
        req = self.req_repo.get_detail_by_code(quote_detail.request_code)
        if req is None:
            raise EntityNotFoundError(f"Không tìm thấy yêu cầu nguồn '{quote_detail.request_code}'.")
        effective_details = self.intake_service._compute_effective_details(req)
        return {
            "quote": quote_detail,
            "request_entity": req,
            "effective_details": effective_details,
            "lot_lines": req.lot_lines or [],
        }

    def list_orders(
        self,
        *,
        service_type: Optional[str] = None,
        status: Optional[str] = None,
        payment_status: Optional[str] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 15,
        actor_role: Optional[str] = None,
    ) -> Tuple[List[ServiceOrderSummaryItem], int]:
        self._assert_read_access(actor_role)
        rows = self.order_repo.list_matching_for_tracking(
            service_type=service_type,
            search=search,
        )
        summaries = [self._to_summary(row) for row in rows]
        if status:
            st = status.strip().upper()
            summaries = [s for s in summaries if s.status == st]
        if payment_status:
            pst = payment_status.strip().upper()
            if pst == "OVERDUE":
                summaries = [s for s in summaries if s.is_payment_overdue]
            else:
                summaries = [s for s in summaries if s.payment_status == pst]
        total = len(summaries)
        start = (page - 1) * page_size
        return summaries[start : start + page_size], total

    def get_order_detail(self, order_code: str, *, actor_role: Optional[str] = None) -> ServiceOrderDetail:
        self._assert_read_access(actor_role)
        code = (order_code or "").strip().upper()
        order = self.order_repo.get_by_order_code(code)
        if order is None:
            raise EntityNotFoundError(f"Không tìm thấy đơn dịch vụ '{order_code}'.")
        return self._to_detail(order, actor_role=actor_role)

    def update_contact_notes(
        self,
        order_code: str,
        *,
        contact_notes: str,
        contact_channel: str = "PHONE",
        entry_type: str = "CONTACT_NOTE",
        actual_contact_at: Optional[str] = None,
        reason: Optional[str] = None,
        impact_summary: Optional[str] = None,
        version: int,
        actor_user_id: Optional[int] = None,
        actor_username: str = "sal_system",
        actor_role: Optional[str] = None,
    ) -> ServiceOrderDetail:
        """
        SAL-07 US2 & US3: Allow SAL to update customer contact notes & log TPL-SAL-002 history
        with strict NFR-01 RBAC, NFR-12 sanitization, SRS 5 optimistic locking (409), and BR-17 audit.
        """
        self._assert_sal_write(actor_role)

        code = (order_code or "").strip().upper()
        order = self.order_repo.get_by_order_code(code)
        if order is None:
            raise EntityNotFoundError(f"Không tìm thấy đơn dịch vụ '{order_code}'.")

        clean_notes = ServiceRequestService.sanitize_plain_text(contact_notes)
        if not clean_notes or len(clean_notes) > 2000:
            raise BusinessRuleViolationError("Ghi chú liên hệ phải từ 1 đến 2000 ký tự.")

        clean_channel = (contact_channel or "PHONE").strip().upper()
        if clean_channel not in {"PHONE", "EMAIL", "MEETING", "INTERNAL", "OTHER"}:
            raise BusinessRuleViolationError("Kênh liên hệ không hợp lệ (PHONE/EMAIL/MEETING/INTERNAL/OTHER).")

        clean_entry_type = (entry_type or "CONTACT_NOTE").strip().upper()
        if clean_entry_type not in {"CONTACT_NOTE", "CHANGE_COORDINATION"}:
            raise BusinessRuleViolationError("Loại ghi nhận liên hệ không hợp lệ (CONTACT_NOTE/CHANGE_COORDINATION).")

        clean_reason = ServiceRequestService.sanitize_plain_text(reason) or None
        if clean_reason and len(clean_reason) > 500:
            raise BusinessRuleViolationError("Lý do trao đổi không được vượt quá 500 ký tự.")

        clean_impact = ServiceRequestService.sanitize_plain_text(impact_summary) or None
        if clean_impact and len(clean_impact) > 500:
            raise BusinessRuleViolationError("Đánh giá ảnh hưởng không được vượt quá 500 ký tự.")

        actual_dt = QuoteService._parse_actual_feedback_at(actual_contact_at)

        if order.version != version:
            raise ConcurrencyConflictError(
                "Hồ sơ đơn vừa bị người khác thay đổi trước đó. Vui lòng tải lại dữ liệu mới nhất trước khi lưu (SRS Mục 5)."
            )

        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        prev_snapshot = order.contact_notes
        live_status, _, _ = self._derive_live_tracking(order)

        ok = self.order_repo.update_contact_with_version_lock(
            order_id=order.id,
            expected_version=version,
            contact_notes=clean_notes,
            actor_username=actor_username,
            now_utc=now_utc,
        )
        if not ok:
            self.db.rollback()
            raise ConcurrencyConflictError(
                "Xung đột phiên bản khi lưu ghi chú liên hệ. Vui lòng tải lại trang và kiểm tra lại (SRS Mục 5)."
            )

        self.order_repo.add_contact_note(
            service_order_id=order.id,
            entry_type=clean_entry_type,
            contact_channel=clean_channel,
            content=clean_notes,
            reason=clean_reason,
            impact_summary=clean_impact,
            previous_note_snapshot=prev_snapshot,
            actual_contact_at=actual_dt,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            created_at=now_utc,
        )
        self.order_repo.add_audit_log(
            service_order_id=order.id,
            action=ServiceOrderAuditAction.CONTACT_NOTE_UPDATED.value,
            previous_status=live_status,
            new_status=live_status,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            reason=clean_reason,
            change_summary=(
                f"Cập nhật ghi chú liên hệ ({clean_channel} / {clean_entry_type}): "
                f"{clean_notes[:120]}"
            ),
        )
        self.db.commit()
        self.db.expire_all()
        logger.info("SAL '%s' updated contact notes on order %s (v%d -> v%d)", actor_username, order.order_code, version, version + 1)
        return self.get_order_detail(order.order_code, actor_role=actor_role)

    def _validate_and_prepare_operational_payload(
        self,
        req: ServiceRequest,
        *,
        shipper_name: Optional[str],
        shipper_phone: Optional[str],
        consignee_name: Optional[str],
        consignee_phone: Optional[str],
    ) -> Dict[str, Any]:
        """Validate all service-specific preconditions before any DB write occurs (NFR-05)."""
        effective_details = self.intake_service._compute_effective_details(req)
        self.intake_service._validate_effective_completeness(
            req.service_type,
            effective_details,
            req.lot_lines or [],
        )

        if req.service_type == PublicServiceCode.FREIGHT.value:
            clean_shipper = ServiceRequestService.sanitize_plain_text(shipper_name)
            clean_consignee = ServiceRequestService.sanitize_plain_text(consignee_name)
            if len(clean_shipper) < 2:
                raise BusinessRuleViolationError(
                    "Đơn vận tải (FREIGHT) bắt buộc nhập đầy đủ tên người giao hàng."
                )
            if len(clean_consignee) < 2:
                raise BusinessRuleViolationError(
                    "Đơn vận tải (FREIGHT) bắt buộc nhập đầy đủ tên người nhận hàng."
                )
            try:
                norm_shipper_phone = ServiceRequestService.normalize_phone(shipper_phone)
            except ValueError as exc:
                raise BusinessRuleViolationError(
                    f"Số điện thoại người giao hàng không hợp lệ: {exc}"
                ) from exc
            try:
                norm_consignee_phone = ServiceRequestService.normalize_phone(consignee_phone)
            except ValueError as exc:
                raise BusinessRuleViolationError(
                    f"Số điện thoại người nhận hàng không hợp lệ: {exc}"
                ) from exc

            pickup = ServiceRequestService.sanitize_plain_text(effective_details.get("pickup_location"))[:255]
            dropoff = ServiceRequestService.sanitize_plain_text(effective_details.get("dropoff_location"))[:255]
            cargo = ServiceRequestService.sanitize_plain_text(effective_details.get("cargo_description"))[:100]
            try:
                weight_val = float(effective_details.get("estimated_weight_kg"))
            except (TypeError, ValueError) as exc:
                raise BusinessRuleViolationError("Khối lượng hàng vận tải phải là số dương.") from exc
            if weight_val <= 0:
                raise BusinessRuleViolationError("Khối lượng hàng vận tải phải lớn hơn 0 kg.")
            weight_int = max(1, int(round(weight_val)))
            pickup_dt = self._parse_iso_to_utc_naive(
                effective_details.get("expected_pickup_time"),
                "thời gian lấy hàng dự kiến",
            )
            return {
                "pickup_address": pickup,
                "delivery_address": dropoff,
                "cargo_type": cargo,
                "cargo_weight_kg": weight_int,
                "expected_pickup_utc": pickup_dt,
                "expected_pickup_time": str(effective_details.get("expected_pickup_time") or ""),
                "shipper_name": clean_shipper[:100],
                "shipper_phone": norm_shipper_phone[:20],
                "consignee_name": clean_consignee[:100],
                "consignee_phone": norm_consignee_phone[:20],
            }

        if req.service_type == PublicServiceCode.RENTAL.value:
            vehicle_type = ServiceRequestService.sanitize_plain_text(
                effective_details.get("desired_vehicle_type")
            )[:150]
            purpose = ServiceRequestService.sanitize_plain_text(effective_details.get("rental_purpose"))[:500]
            start_utc = self._parse_iso_to_utc_naive(
                effective_details.get("expected_start_time"),
                "thời điểm bắt đầu thuê",
            )
            end_utc = self._parse_iso_to_utc_naive(
                effective_details.get("expected_end_time"),
                "thời điểm kết thúc thuê",
            )
            if end_utc <= start_utc:
                raise BusinessRuleViolationError(
                    "Thời điểm kết thúc thuê phải sau thời điểm bắt đầu thuê."
                )
            rec_name = ServiceRequestService.sanitize_plain_text(consignee_name) or req.contact_name
            if consignee_phone and consignee_phone.strip():
                try:
                    rec_phone = ServiceRequestService.normalize_phone(consignee_phone)
                except ValueError as exc:
                    raise BusinessRuleViolationError(f"Số điện thoại người nhận xe không hợp lệ: {exc}") from exc
            else:
                rec_phone = req.phone_normalized
            return {
                "desired_vehicle_type": vehicle_type,
                "rental_purpose": purpose,
                "expected_start_utc": start_utc,
                "expected_end_utc": end_utc,
                "expected_start_time": str(effective_details.get("expected_start_time") or ""),
                "expected_end_time": str(effective_details.get("expected_end_time") or ""),
                "recipient_name": rec_name[:200],
                "recipient_phone": rec_phone[:20],
            }

        # WAREHOUSE
        cargo_desc = ServiceRequestService.sanitize_plain_text(effective_details.get("cargo_description"))[:500]
        inbound_utc = self._parse_iso_to_utc_naive(
            effective_details.get("expected_inbound_time"),
            "thời gian nhập kho dự kiến",
        )
        outbound_utc = self._parse_iso_to_utc_naive(
            effective_details.get("expected_outbound_time"),
            "thời gian xuất kho dự kiến",
        )
        if outbound_utc <= inbound_utc:
            raise BusinessRuleViolationError(
                "Thời gian xuất kho dự kiến phải sau thời gian nhập kho dự kiến."
            )
        lot_lines = list(req.lot_lines or [])
        if not lot_lines:
            raise BusinessRuleViolationError(
                "Đơn kho lưu (WAREHOUSE) bắt buộc có ít nhất một dòng hàng theo đơn vị đếm cố định (BR-10)."
            )
        prepared_lot_lines: List[Dict[str, Any]] = []
        for idx, line in enumerate(lot_lines, start=1):
            unit = (line.counting_unit or "").strip().upper()
            if not unit or unit not in ALLOWED_COUNTING_UNITS:
                raise BusinessRuleViolationError(
                    f"Dòng hàng #{idx}: đơn vị đếm '{line.counting_unit}' không hợp lệ theo chuẩn kho (BR-10)."
                )
            qty = int(line.quantity or 0)
            if qty <= 0:
                raise BusinessRuleViolationError(
                    f"Dòng hàng #{idx}: số lượng dự kiến phải là số nguyên dương (BR-10)."
                )
            desc = (
                ServiceRequestService.sanitize_plain_text(line.item_description)
                or cargo_desc
            )[:300]
            prepared_lot_lines.append(
                {
                    "item_description": desc,
                    "counting_unit": unit,
                    "planned_quantity": qty,
                }
            )
        c_name = ServiceRequestService.sanitize_plain_text(shipper_name or consignee_name) or req.contact_name
        raw_c_phone = shipper_phone or consignee_phone
        if raw_c_phone and raw_c_phone.strip():
            try:
                c_phone = ServiceRequestService.normalize_phone(raw_c_phone)
            except ValueError as exc:
                raise BusinessRuleViolationError(f"Số điện thoại liên hệ kho không hợp lệ: {exc}") from exc
        else:
            c_phone = req.phone_normalized
        return {
            "cargo_description": cargo_desc,
            "expected_inbound_utc": inbound_utc,
            "expected_outbound_utc": outbound_utc,
            "expected_inbound_time": str(effective_details.get("expected_inbound_time") or ""),
            "expected_outbound_time": str(effective_details.get("expected_outbound_time") or ""),
            "contact_name": c_name[:200],
            "contact_phone": c_phone[:20],
            "lot_lines": prepared_lot_lines,
        }

    @staticmethod
    def _serialize_snapshot_json(service_type: str, op_payload: Dict[str, Any], op_code: str) -> str:
        clean: Dict[str, Any] = {"operational_record_code": op_code, "service_type": service_type}
        for k, v in op_payload.items():
            if not k.endswith("_utc"):
                clean[k] = v
        return json.dumps(clean, ensure_ascii=False)

    def confirm_quote_and_create_order(
        self,
        quote_code: str,
        *,
        payment_due_date: date,
        quote_version: int,
        committed_schedule_summary: Optional[str] = None,
        contact_channel: Optional[str] = "EMAIL",
        actual_feedback_at: Optional[str] = None,
        feedback_content: Optional[str] = None,
        evidence_filename: Optional[str] = None,
        evidence_bytes: Optional[bytes] = None,
        shipper_name: Optional[str] = None,
        shipper_phone: Optional[str] = None,
        consignee_name: Optional[str] = None,
        consignee_phone: Optional[str] = None,
        actor_user_id: Optional[int] = None,
        actor_username: str = "sal_system",
        actor_role: Optional[str] = None,
    ) -> ServiceOrderDetail:
        """
        SAL-06 US1 & US2: Atomically confirm a valid quote (SENT+evidence or ACCEPTED),
        create a single CONFIRMED ServiceOrder with immutable snapshots (BR-16), transition
        ServiceRequest to CONFIRMED, initialize operational record (Trip / RentalRecord / WarehouseLot),
        and enforce BR-05 / NFR-05 atomic rollback.
        """
        self._assert_sal_write(actor_role)

        code_norm = (quote_code or "").strip().upper()
        quote = self.quote_repo.get_by_quote_code(code_norm)
        if quote is None:
            raise EntityNotFoundError(f"Không tìm thấy báo giá '{quote_code}'.")

        req = (
            self.req_repo.get_detail_by_code(quote.service_request.request_code)
            if quote.service_request
            else None
        )
        if req is None:
            raise EntityNotFoundError("Không tìm thấy yêu cầu dịch vụ nguồn của báo giá.")

        # BR-05 idempotency check: same request & same quote already confirmed -> return existing order safely
        existing_order = self.order_repo.get_by_request_id(req.id)
        if existing_order is not None:
            if existing_order.quote_id == quote.id:
                return self._to_detail(existing_order, idempotent_replay=True)
            raise BusinessRuleViolationError(
                f"Yêu cầu '{req.request_code}' đã có đơn dịch vụ '{existing_order.order_code}'; mỗi yêu cầu chỉ sinh tối đa một đơn (BR-05)."
            )

        if req.status == ServiceRequestStatus.CLOSED_LOST.value:
            raise BusinessRuleViolationError(
                f"Yêu cầu '{req.request_code}' đã đóng (CLOSED_LOST), không thể tạo đơn dịch vụ (BR-05)."
            )
        if req.order_code or req.status == ServiceRequestStatus.CONFIRMED.value:
            raise BusinessRuleViolationError(
                f"Yêu cầu '{req.request_code}' đã xác nhận đơn trước đó (BR-05)."
            )

        # Dual confirmation paths per spec FR-001: SENT (not expired) OR already ACCEPTED (SAL-05)
        eff_status, is_expired = QuoteService._compute_effective_status(quote)
        need_mark_accepted = False
        parsed_evidence: Optional[Tuple[str, str, str, bytes]] = None
        clean_channel = (contact_channel or "EMAIL").strip().upper()
        clean_feedback_content: Optional[str] = None
        actual_feedback_dt: Optional[datetime] = None

        if quote.status == QuoteStatus.SENT.value:
            if is_expired or eff_status == "EXPIRED":
                raise BusinessRuleViolationError(
                    f"Báo giá '{quote.quote_code}' đã quá hạn hiệu lực ({quote.valid_until.strftime('%d/%m/%Y')} 23:59:59 Asia/Ho_Chi_Minh), không thể tạo đơn (BR-04)."
                )
            if quote.feedback is not None:
                raise BusinessRuleViolationError("Báo giá này đã có phản hồi khách hàng trước đó.")
            if clean_channel not in {"PHONE", "EMAIL", "MEETING", "OTHER"}:
                raise BusinessRuleViolationError("Kênh xác nhận không hợp lệ (PHONE/EMAIL/MEETING/OTHER).")
            actual_feedback_dt = QuoteService._parse_actual_feedback_at(actual_feedback_at)
            clean_feedback_content = ServiceRequestService.sanitize_plain_text(feedback_content) or None
            if clean_feedback_content and len(clean_feedback_content) > 2000:
                raise BusinessRuleViolationError("Nội dung xác nhận không được vượt quá 2000 ký tự.")
            parsed_evidence = QuoteService._validate_evidence_payload(evidence_filename, evidence_bytes)
            if not clean_feedback_content and parsed_evidence is None:
                raise BusinessRuleViolationError(
                    "Vui lòng nhập nội dung xác nhận chấp thuận hoặc đính kèm tệp bằng chứng (PDF/JPG/PNG) trước khi tạo đơn."
                )
            if clean_feedback_content and len(clean_feedback_content) < 3 and parsed_evidence is None:
                raise BusinessRuleViolationError(
                    "Nội dung xác nhận tối thiểu 3 ký tự nếu không đính kèm tệp bằng chứng."
                )
            need_mark_accepted = True
        elif quote.status == QuoteStatus.ACCEPTED.value:
            need_mark_accepted = False
        else:
            raise BusinessRuleViolationError(
                f"Chỉ báo giá ở trạng thái SENT còn hiệu lực hoặc ACCEPTED mới được xác nhận tạo đơn; trạng thái hiện tại là {quote.status} (BR-04)."
            )

        if quote.version != quote_version:
            raise ConcurrencyConflictError(
                "Phiên bản báo giá vừa thay đổi đồng thời. Vui lòng tải lại trang trước khi xác nhận tạo đơn."
            )

        # Customer must remain ACTIVE at confirmation time
        if req.customer_id is None or req.customer is None:
            raise BusinessRuleViolationError("Yêu cầu chưa gắn hồ sơ khách hàng ACTIVE (SAL-01).")
        if req.customer.status != CustomerStatus.ACTIVE.value:
            raise BusinessRuleViolationError(
                f"Khách hàng '{req.customer.customer_code}' đang ở trạng thái INACTIVE, không thể tạo đơn dịch vụ."
            )

        # Monetary & line checks
        if not quote.lines or int(quote.total_amount_vnd) <= 0:
            raise BusinessRuleViolationError("Báo giá chưa có giá trị dương (> 0 VND) hợp lệ để tạo đơn (BR-03).")

        today_hcm = self.quote_service._now_hcm().date()
        if payment_due_date < today_hcm:
            raise BusinessRuleViolationError(
                f"Ngày đến hạn thanh toán ({payment_due_date.strftime('%d/%m/%Y')}) không được nhỏ hơn ngày hiện tại ({today_hcm.strftime('%d/%m/%Y')} Asia/Ho_Chi_Minh)."
            )

        clean_schedule = (
            ServiceRequestService.sanitize_plain_text(committed_schedule_summary)
            or quote.expected_schedule_summary
        )
        if len(clean_schedule) < 3 or len(clean_schedule) > 300:
            raise BusinessRuleViolationError("Thời gian cam kết thực hiện đơn phải từ 3 đến 300 ký tự.")

        # Service-specific operational preconditions (MUST pass 100% before DB/file writes)
        op_payload = self._validate_and_prepare_operational_payload(
            req,
            shipper_name=shipper_name,
            shipper_phone=shipper_phone,
            consignee_name=consignee_name,
            consignee_phone=consignee_phone,
        )

        # Generate unique codes before entering transaction
        order_code = self._generate_unique_code("ORD", self.order_repo.exists_order_code)
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        written_path: Optional[str] = None

        try:
            # 1. If quote was SENT, atomically transition SENT -> ACCEPTED and persist feedback + evidence
            if need_mark_accepted:
                ok_q = self.quote_repo.transition_sent_with_version_lock(
                    quote.id,
                    quote_version,
                    {"status": QuoteStatus.ACCEPTED.value, "updated_at": now_utc},
                )
                if not ok_q:
                    self.db.rollback()
                    raise ConcurrencyConflictError("Xung đột phiên bản khi ghi nhận chấp thuận báo giá.")

                orig_name: Optional[str] = None
                stored_name: Optional[str] = None
                mime_type: Optional[str] = None
                size_bytes: Optional[int] = None
                if parsed_evidence is not None:
                    orig_name, stored_name, mime_type, raw_bytes = parsed_evidence
                    upload_dir = QuoteService._upload_dir()
                    os.makedirs(upload_dir, exist_ok=True)
                    written_path = os.path.join(upload_dir, stored_name)
                    with open(written_path, "wb") as fh:
                        fh.write(raw_bytes)
                    size_bytes = len(raw_bytes)

                self.quote_repo.add_feedback(
                    quote_id=quote.id,
                    outcome=QuoteStatus.ACCEPTED.value,
                    contact_channel=clean_channel,
                    actual_feedback_at=actual_feedback_dt,
                    feedback_content=clean_feedback_content,
                    evidence_original_name=orig_name,
                    evidence_stored_name=stored_name,
                    evidence_content_type=mime_type,
                    evidence_size_bytes=size_bytes,
                    recorded_by_user_id=actor_user_id,
                    recorded_by_username=actor_username,
                )
                self.quote_repo.add_audit_log(
                    quote_id=quote.id,
                    action=QuoteAuditAction.ACCEPTED.value,
                    previous_status=QuoteStatus.SENT.value,
                    new_status=QuoteStatus.ACCEPTED.value,
                    total_amount_vnd=int(quote.total_amount_vnd),
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    change_summary=f"Chấp thuận báo giá ({clean_channel}) đồng thời tạo đơn {order_code}.",
                )

            # 2. Create immutable OrderCustomerSnapshot inline inside the SAME transaction (BR-16 / NFR-05)
            cust = req.customer
            snapshot = OrderCustomerSnapshot(
                customer_id=cust.id,
                service_request_id=req.id,
                order_code=order_code,
                service_type=req.service_type,
                order_status=ServiceOrderStatus.CONFIRMED.value,
                snapshot_customer_code=cust.customer_code,
                snapshot_customer_type=cust.customer_type,
                snapshot_customer_name=cust.name,
                snapshot_contact_name=cust.contact_name,
                snapshot_phone=cust.phone_normalized,
                snapshot_email=cust.email,
                snapshot_address=cust.address,
                created_at=now_utc,
            )
            self.db.add(snapshot)
            self.db.flush()

            # 3. Create initial operational record matching service_type (SRS 4.2)
            linked_trip_id: Optional[int] = None
            linked_rental_id: Optional[int] = None
            linked_warehouse_lot_id: Optional[int] = None
            op_code: str = ""
            initial_op_status: str = ""

            if req.service_type == PublicServiceCode.FREIGHT.value:
                op_code = self._generate_unique_code("TRP", self.order_repo.exists_trip_code)
                initial_op_status = TripStatus.UNASSIGNED.value
                trip = Trip(
                    reference_code=op_code,
                    sender_name=op_payload["shipper_name"],
                    sender_phone=op_payload["shipper_phone"],
                    pickup_address=op_payload["pickup_address"],
                    delivery_address=op_payload["delivery_address"],
                    cargo_weight_kg=op_payload["cargo_weight_kg"],
                    cargo_type=op_payload["cargo_type"],
                    estimated_start_time=op_payload["expected_pickup_utc"],
                    status=TripStatus.UNASSIGNED.value,
                    assigned_truck_id=None,
                    assigned_driver_id=None,
                    notes=(
                        f"Đơn {order_code} • Người nhận: {op_payload['consignee_name']} "
                        f"({op_payload['consignee_phone']})"
                    )[:500],
                    created_at=now_utc,
                    updated_at=now_utc,
                )
                self.db.add(trip)
                self.db.flush()
                linked_trip_id = trip.id
            elif req.service_type == PublicServiceCode.RENTAL.value:
                op_code = self._generate_unique_code("RNT", self.order_repo.exists_rental_code)
                initial_op_status = RentalStatus.UNASSIGNED.value
                rental = RentalRecord(
                    rental_code=op_code,
                    customer_id=cust.id,
                    status=RentalStatus.UNASSIGNED.value,
                    desired_vehicle_type=op_payload["desired_vehicle_type"],
                    expected_start_time=op_payload["expected_start_utc"],
                    expected_end_time=op_payload["expected_end_utc"],
                    rental_purpose=op_payload["rental_purpose"],
                    recipient_name=op_payload["recipient_name"],
                    recipient_phone=op_payload["recipient_phone"],
                    assigned_truck_id=None,
                    created_at=now_utc,
                    updated_at=now_utc,
                )
                self.db.add(rental)
                self.db.flush()
                linked_rental_id = rental.id
            else:
                op_code = self._generate_unique_code("LOT", self.order_repo.exists_lot_code)
                initial_op_status = WarehouseLotStatus.WAITING_RECEIPT.value
                lot = WarehouseLot(
                    lot_code=op_code,
                    customer_id=cust.id,
                    status=WarehouseLotStatus.WAITING_RECEIPT.value,
                    cargo_description=op_payload["cargo_description"],
                    expected_inbound_time=op_payload["expected_inbound_utc"],
                    expected_outbound_time=op_payload["expected_outbound_utc"],
                    contact_name=op_payload["contact_name"],
                    contact_phone=op_payload["contact_phone"],
                    created_at=now_utc,
                    updated_at=now_utc,
                )
                for line in op_payload["lot_lines"]:
                    lot.lines.append(
                        WarehouseLotLine(
                            item_description=line["item_description"],
                            counting_unit=line["counting_unit"],
                            planned_quantity=line["planned_quantity"],
                            current_stock_quantity=0,
                        )
                    )
                self.db.add(lot)
                self.db.flush()
                linked_warehouse_lot_id = lot.id

            # 4. Create ServiceOrder + immutable fee line snapshots
            snapshot_json = self._serialize_snapshot_json(req.service_type, op_payload, op_code)
            order = ServiceOrder(
                order_code=order_code,
                service_request_id=req.id,
                quote_id=quote.id,
                customer_id=cust.id,
                customer_snapshot_id=snapshot.id,
                service_type=req.service_type,
                status=ServiceOrderStatus.CONFIRMED.value,
                operational_status=initial_op_status,
                locked_quote_code=quote.quote_code,
                locked_quote_version=quote.version_number,
                locked_amount_vnd=int(quote.total_amount_vnd),
                scope_summary=quote.scope_summary,
                committed_schedule_summary=clean_schedule,
                conditions=quote.conditions,
                service_snapshot_json=snapshot_json,
                payment_due_date=payment_due_date,
                linked_trip_id=linked_trip_id,
                linked_rental_id=linked_rental_id,
                linked_warehouse_lot_id=linked_warehouse_lot_id,
                confirmed_by_user_id=actor_user_id,
                confirmed_by_username=actor_username,
                confirmed_at=now_utc,
                version=1,
            )
            for qline in quote.lines or []:
                order.lines.append(
                    ServiceOrderLine(
                        line_order=qline.line_order,
                        description=qline.description,
                        unit=qline.unit,
                        quantity=qline.quantity,
                        unit_price_vnd=int(qline.unit_price_vnd),
                        line_amount_vnd=int(qline.line_amount_vnd),
                        notes=qline.notes,
                    )
                )
            self.db.add(order)
            self.db.flush()

            # 5. Lock & move ServiceRequest -> CONFIRMED with linked order_code & linked_trip_id
            prev_req_status = req.status
            ok_req = self.order_repo.transition_request_confirmed_with_version_lock(
                request_id=req.id,
                expected_version=req.version,
                order_code=order_code,
                linked_trip_id=linked_trip_id,
                now_utc=now_utc,
            )
            if not ok_req:
                raise ConcurrencyConflictError(
                    "Yêu cầu dịch vụ vừa thay đổi hoặc đã được xác nhận tạo đơn bởi phiên làm việc khác (BR-05)."
                )

            self.req_audit_repo.add_audit_log(
                service_request_id=req.id,
                action=ServiceRequestAuditAction.STATUS_CHANGED.value,
                previous_status=prev_req_status,
                new_status=ServiceRequestStatus.CONFIRMED.value,
                actor_user_id=actor_user_id,
                actor_username=actor_username,
                change_summary=(
                    f"Xác nhận báo giá {quote.quote_code} -> tạo đơn {order_code} "
                    f"({op_code}: {initial_op_status})."
                ),
            )
            self.order_repo.add_audit_log(
                service_order_id=order.id,
                action=ServiceOrderAuditAction.CREATED_CONFIRMED.value,
                previous_status=None,
                new_status=ServiceOrderStatus.CONFIRMED.value,
                actor_user_id=actor_user_id,
                actor_username=actor_username,
                change_summary=(
                    f"Tạo đơn CONFIRMED từ {quote.quote_code} (v{quote.version_number}), "
                    f"giá trị {QuoteService.format_vnd(order.locked_amount_vnd)}, "
                    f"hạn thanh toán {payment_due_date.strftime('%d/%m/%Y')}, "
                    f"khởi tạo vận hành {op_code} ({initial_op_status})."
                ),
            )

            self.db.commit()
            self.db.expire_all()
        except IntegrityError as exc:
            self.db.rollback()
            if written_path and os.path.exists(written_path):
                try:
                    os.remove(written_path)
                except OSError:
                    pass
            logger.warning("Integrity conflict confirming quote %s: %s", quote_code, exc)
            raise ConcurrencyConflictError(
                "Yêu cầu hoặc báo giá vừa được xác nhận tạo đơn ở phiên làm việc khác (BR-05)."
            ) from exc
        except Exception:
            self.db.rollback()
            if written_path and os.path.exists(written_path):
                try:
                    os.remove(written_path)
                except OSError:
                    pass
            raise

        logger.info(
            "SAL '%s' confirmed quote %s -> order %s (%s, %s=%s)",
            actor_username,
            quote.quote_code,
            order_code,
            req.service_type,
            initial_op_status,
            op_code,
        )
        return self.get_order_detail(order_code, actor_role=actor_role)
