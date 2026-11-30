from datetime import date, datetime, timezone
from decimal import Decimal
import secrets
import threading
from typing import Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError, ConflictError, EntityNotFoundError
from src.core.logging import get_logger
from src.core.security import PermissionDeniedError
from src.models.order_surcharge import SurchargeStatus
from src.models.payment_due_date_log import PaymentDueDateAuditLog
from src.models.payment_exception import (
    CancellationExceptionStatus,
    CancellationFinancialException,
)
from src.models.public_content import PublicServiceCode
from src.models.service_order import (
    ServiceOrder,
    ServiceOrderAuditAction,
    ServiceOrderStatus,
)
from src.models.user import UserRole
from src.repositories.receivable_repo import ReceivableRepository
from src.schemas.payment_receivable import (
    CancellationExceptionItem,
    CreateCancellationExceptionRequest,
    DueDateChangeItem,
    ReceivableAggregateTotals,
    ReceivableCoordinationItem,
    ReceivableDetail,
    ReceivableReferenceQuoteItem,
    ReceivableSummaryItem,
    ReceivableSurchargeBreakdownItem,
    UpdatePaymentDueDateRequest,
)
from src.schemas.service_order import ServiceOrderAuditItem, ServiceOrderLineItem
from src.services.quote_service import QuoteService
from src.services.service_order_service import ServiceOrderService

logger = get_logger("receivable_service")

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
_RECEIVABLE_LOCK = threading.Lock()

_FULL_READ_ROLES = {
    UserRole.FIN.value,
    UserRole.SAL.value,
    UserRole.MGR.value,
}
_DUE_DATE_WRITE_ROLES = {
    UserRole.SAL.value,
    UserRole.FIN.value,
}

_COORDINATION_SCOPE_BY_ROLE = {
    UserRole.DSP.value: {
        PublicServiceCode.FREIGHT.value,
        PublicServiceCode.RENTAL.value,
    },
    UserRole.WHS.value: {
        PublicServiceCode.WAREHOUSE.value,
    },
}

_QUOTE_EXCLUSION_LABELS = {
    "DRAFT": "Bản báo giá nháp (DRAFT) — chưa phát hành và chưa chốt thành đơn (BR-13).",
    "SENT": "Bản báo giá đã gửi (SENT) — chưa phải bản chốt cuối cùng của đơn (BR-13).",
    "REJECTED": "Bản báo giá bị từ chối (REJECTED) — không có hiệu lực tính phải thu.",
    "EXPIRED": "Bản báo giá hết hạn (EXPIRED) — không có hiệu lực tính phải thu.",
    "SUPERSEDED": "Phiên bản báo giá cũ đã bị thay thế (SUPERSEDED) — không cộng trùng vào đơn.",
}


class ReceivableService:
    """
    Business logic for PAY-01 Payment Receivable Determination:
    - Exact BR-13 integer VND receivable calculation reusing ServiceOrderService
    - Separation of APPROVED surcharges vs PENDING/REJECTED & non-effective quotes
    - Cancelled order zero-receivable handling & FIN-approved exceptional obligations
    - Strict NFR-01 RBAC & DSP/WHS scoped coordination views
    """

    def __init__(self, db: Session):
        self.db = db
        self.repo = ReceivableRepository(db)
        self.order_service = ServiceOrderService(db)
        self.quote_service = QuoteService(db)

    @staticmethod
    def _now_utc() -> datetime:
        return datetime.now(timezone.utc).replace(tzinfo=None)

    def _format_hcm(self, dt: Optional[datetime]) -> str:
        if dt is None:
            return "-"
        return self.quote_service._format_hcm(dt)

    @staticmethod
    def _assert_full_read_access(actor_role: Optional[str]) -> None:
        if actor_role not in _FULL_READ_ROLES:
            raise PermissionDeniedError(
                "Bạn không có quyền truy cập phân hệ xác định khoản phải thu (NFR-01 / PAY-01)."
            )

    @staticmethod
    def _assert_fin_write_access(actor_role: Optional[str]) -> None:
        if actor_role != UserRole.FIN.value:
            raise PermissionDeniedError(
                "Chỉ nhân viên Tài chính (FIN) mới được phê duyệt nghĩa vụ tài chính ngoại lệ (PAY-01 / NFR-01)."
            )

    @staticmethod
    def _assert_due_date_write_access(actor_role: Optional[str]) -> None:
        if actor_role not in _DUE_DATE_WRITE_ROLES:
            raise PermissionDeniedError(
                "Chỉ nhân viên Kinh doanh (SAL) hoặc Tài chính (FIN) mới được cập nhật ngày đến hạn thanh toán (PAY-04 / NFR-01)."
            )

    @staticmethod
    def _to_due_date_item(
        row: PaymentDueDateAuditLog,
        order_code: str,
        *,
        format_fn,
        idempotent_replay: bool = False,
    ) -> DueDateChangeItem:
        return DueDateChangeItem(
            id=row.id,
            order_code=order_code,
            previous_due_date_display=row.previous_due_date.strftime("%d/%m/%Y"),
            new_due_date_display=row.new_due_date.strftime("%d/%m/%Y"),
            was_overdue_before=bool(row.was_overdue_before),
            remaining_amount_snapshot_vnd=int(row.remaining_amount_snapshot_vnd),
            reason=row.reason,
            updated_by_username=row.updated_by_username,
            updated_by_role=row.updated_by_role,
            created_at_display=format_fn(row.created_at),
            idempotent_replay=idempotent_replay,
        )

    @staticmethod
    def _assert_coordination_access(actor_role: Optional[str], service_type: str) -> None:
        if actor_role in _FULL_READ_ROLES:
            return
        allowed = _COORDINATION_SCOPE_BY_ROLE.get(actor_role or "")
        if not allowed or service_type not in allowed:
            raise PermissionDeniedError(
                f"Vai trò '{actor_role}' không có quyền xem thông tin phối hợp cho đơn dịch vụ '{service_type}' (NFR-01)."
            )

    def _generate_exception_code(self) -> str:
        date_part = self.quote_service._now_hcm().strftime("%Y%m%d")
        for _ in range(15):
            code = f"EXC-{date_part}-{secrets.token_hex(3).upper()}"
            if not self.repo.exists_exception_code(code):
                return code
        return f"EXC-{date_part}-{secrets.token_hex(4).upper()}"

    def _to_exception_item(
        self,
        exc_row: CancellationFinancialException,
        order_code: str,
        *,
        idempotent_replay: bool = False,
    ) -> CancellationExceptionItem:
        return CancellationExceptionItem(
            id=exc_row.id,
            exception_code=exc_row.exception_code,
            order_code=order_code,
            amount_vnd=int(exc_row.amount_vnd),
            status=exc_row.status,
            reason=exc_row.reason,
            reference_note=exc_row.reference_note,
            approved_by_username=exc_row.approved_by_username,
            approved_at_display=self._format_hcm(exc_row.approved_at),
            idempotent_replay=idempotent_replay,
        )

    def _to_summary_row(
        self, order: ServiceOrder
    ) -> Tuple[ReceivableSummaryItem, str]:
        snap = order.customer_snapshot
        live_status, assignment, _ = self.order_service._derive_live_tracking(order)
        financial = self.order_service._compute_financial_summary(order, live_status)

        pending_cnt = sum(
            1
            for s in (order.surcharges or [])
            if s.status == SurchargeStatus.PENDING.value
        )
        exceptions = list(getattr(order, "financial_exceptions", None) or [])
        exc_total = sum(int(e.amount_vnd) for e in exceptions)
        is_active = live_status != ServiceOrderStatus.CANCELLED.value

        item = ReceivableSummaryItem(
            order_code=order.order_code,
            customer_id=int(order.customer_id),
            service_type=order.service_type,
            order_status=live_status,
            operational_status=assignment.operational_status,
            snapshot_customer_code=snap.snapshot_customer_code if snap else "",
            snapshot_customer_name=snap.snapshot_customer_name if snap else "",
            locked_quote_code=order.locked_quote_code,
            locked_amount_vnd=financial.locked_amount_vnd,
            approved_surcharges_vnd=financial.approved_surcharges_vnd,
            pending_surcharges_count=pending_cnt,
            total_receivable_vnd=financial.total_receivable_vnd,
            collected_amount_vnd=financial.collected_amount_vnd,
            remaining_amount_vnd=financial.remaining_amount_vnd,
            payment_status=financial.payment_status,
            payment_due_date_display=financial.payment_due_date_display,
            payment_due_date_iso=order.payment_due_date.isoformat(),
            is_payment_overdue=financial.is_payment_overdue,
            is_receivable_active=is_active,
            exception_obligations_count=len(exceptions),
            exception_total_vnd=exc_total,
        )
        return item, live_status

    def list_filter_customers(self, *, actor_role: Optional[str]) -> List[Dict[str, object]]:
        self._assert_full_read_access(actor_role)
        return self.repo.list_filter_customers()

    def list_receivables(
        self,
        *,
        actor_role: Optional[str],
        customer_id: Optional[int] = None,
        service_type: Optional[str] = None,
        payment_status: Optional[str] = None,
        order_status: Optional[str] = None,
        due_date_from: Optional[date] = None,
        due_date_to: Optional[date] = None,
        overdue_only: Optional[bool] = None,
        include_cancelled: bool = False,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 15,
    ) -> Tuple[List[ReceivableSummaryItem], ReceivableAggregateTotals, int]:
        self._assert_full_read_access(actor_role)

        if due_date_from is not None and due_date_to is not None and due_date_from > due_date_to:
            raise BusinessRuleViolationError(
                "Khoảng ngày đến hạn không hợp lệ: ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc."
            )

        orders = self.repo.list_receivable_orders(
            customer_id=customer_id,
            service_type=service_type,
            due_date_from=due_date_from,
            due_date_to=due_date_to,
            search=search,
        )
        status_norm = order_status.strip().upper() if order_status and order_status.strip() else None
        pay_norm = payment_status.strip().upper() if payment_status and payment_status.strip() else None
        show_cancelled = bool(
            include_cancelled
            or status_norm == ServiceOrderStatus.CANCELLED.value
            or pay_norm == "NOT_APPLICABLE"
        )

        filtered: List[ReceivableSummaryItem] = []
        totals = ReceivableAggregateTotals(
            snapshot_at_display=self._format_hcm(self._now_utc())
        )

        for order in orders:
            item, live_status = self._to_summary_row(order)
            if not show_cancelled and live_status == ServiceOrderStatus.CANCELLED.value:
                continue
            if status_norm and live_status != status_norm:
                continue
            if pay_norm and item.payment_status != pay_norm:
                continue
            if overdue_only is True and not item.is_payment_overdue:
                continue
            if overdue_only is False and item.is_payment_overdue:
                continue

            filtered.append(item)
            if item.is_receivable_active:
                totals.active_order_count += 1
                totals.total_receivable_vnd += item.total_receivable_vnd
                totals.total_collected_vnd += item.collected_amount_vnd
                totals.total_remaining_vnd += item.remaining_amount_vnd
                if item.payment_status == "UNPAID":
                    totals.unpaid_count += 1
                elif item.payment_status == "PARTIALLY_PAID":
                    totals.partially_paid_count += 1
                elif item.payment_status == "PAID":
                    totals.paid_count += 1
                if item.is_payment_overdue:
                    totals.overdue_count += 1
                    totals.overdue_remaining_vnd += item.remaining_amount_vnd

        total = len(filtered)
        start = max(0, (page - 1) * page_size)
        return filtered[start : start + page_size], totals, total

    def get_receivable_detail(
        self, order_code: str, *, actor_role: Optional[str]
    ) -> ReceivableDetail:
        self._assert_full_read_access(actor_role)

        order = self.repo.get_order_for_receivable(order_code)
        if order is None:
            raise EntityNotFoundError(
                f"Không tìm thấy hồ sơ khoản phải thu cho đơn '{order_code.strip().upper()}'."
            )

        summary, live_status = self._to_summary_row(order)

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

        approved_surcharges: List[ReceivableSurchargeBreakdownItem] = []
        non_approved_surcharges: List[ReceivableSurchargeBreakdownItem] = []
        for s in (order.surcharges or []):
            is_app = s.status == SurchargeStatus.APPROVED.value
            sb = ReceivableSurchargeBreakdownItem(
                surcharge_code=s.surcharge_code,
                reason=s.reason,
                amount_vnd=int(s.amount_vnd),
                status=s.status,
                included_in_receivable=(is_app and summary.is_receivable_active),
                requested_by_username=s.requested_by_username,
                requested_at_display=self._format_hcm(s.requested_at),
                reviewed_by_username=s.reviewed_by_username,
                reviewed_at_display=self._format_hcm(s.reviewed_at)
                if s.reviewed_at
                else None,
            )
            if is_app:
                approved_surcharges.append(sb)
            else:
                non_approved_surcharges.append(sb)

        other_quotes_rows = self.repo.list_other_quotes_for_request(
            order.service_request_id, order.locked_quote_code
        )
        reference_other_quotes = [
            ReceivableReferenceQuoteItem(
                quote_code=q.quote_code,
                version_number=int(q.version_number),
                status=q.status,
                total_amount_vnd=int(q.total_amount_vnd),
                exclusion_reason=_QUOTE_EXCLUSION_LABELS.get(
                    q.status,
                    f"Bản báo giá trạng thái {q.status} không phải bản chốt thành đơn.",
                ),
            )
            for q in other_quotes_rows
        ]

        exceptions = [
            self._to_exception_item(e, order.order_code)
            for e in (order.financial_exceptions or [])
        ]

        from src.services.payment_service import PaymentService

        pay_mapper = PaymentService(self.db)
        payment_transactions = [
            pay_mapper.to_item(tx, order.order_code, actor_role=actor_role)
            for tx in (getattr(order, "payment_transactions", None) or [])
        ]

        due_date_history = [
            self._to_due_date_item(dlog, order.order_code, format_fn=self._format_hcm)
            for dlog in (getattr(order, "due_date_logs", None) or [])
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
                created_at_display=self._format_hcm(a.created_at),
            )
            for a in (order.audit_logs or [])
        ]

        return ReceivableDetail(
            **summary.model_dump(),
            version=int(order.version),
            locked_quote_version=int(order.locked_quote_version),
            confirmed_by_username=order.confirmed_by_username,
            confirmed_at_display=self._format_hcm(order.confirmed_at),
            cancelled_at_display=self._format_hcm(order.cancelled_at)
            if order.cancelled_at
            else None,
            cancellation_reason=order.cancellation_reason,
            locked_quote_lines=lines,
            approved_surcharges=approved_surcharges,
            non_approved_surcharges=non_approved_surcharges,
            reference_other_quotes=reference_other_quotes,
            exception_obligations=exceptions,
            payment_transactions=payment_transactions,
            due_date_history=due_date_history,
            can_edit_pricing_sources=False,
            can_create_cancellation_exception=(
                actor_role == UserRole.FIN.value
                and live_status == ServiceOrderStatus.CANCELLED.value
            ),
            can_record_payment=(
                actor_role == UserRole.FIN.value
                and summary.is_receivable_active
                and summary.remaining_amount_vnd > 0
            ),
            can_update_due_date=(
                actor_role in _DUE_DATE_WRITE_ROLES
                and summary.is_receivable_active
            ),
            audit_logs=audits,
        )

    def update_payment_due_date(
        self,
        order_code: str,
        payload: UpdatePaymentDueDateRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> DueDateChangeItem:
        """
        PAY-04: SAL or FIN updates payment_due_date on a non-cancelled order with mandatory reason & audit.
        Never touches operational schedules (Trip/Rental/WarehouseLot) and preserves prior overdue trace.
        """
        self._assert_due_date_write_access(actor_role)
        now_utc = self._now_utc()

        with _RECEIVABLE_LOCK:
            self.db.expire_all()
            order = self.repo.get_order_for_receivable(order_code)
            if order is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy đơn dịch vụ '{order_code.strip().upper()}'."
                )

            if payload.idempotency_key:
                existing = self.repo.get_due_date_log_by_idempotency_key(
                    service_order_id=order.id,
                    idempotency_key=payload.idempotency_key,
                )
                if existing is not None:
                    logger.info(
                        "PAY-04 idempotent due date replay on order %s",
                        order.order_code,
                    )
                    return self._to_due_date_item(
                        existing,
                        order.order_code,
                        format_fn=self._format_hcm,
                        idempotent_replay=True,
                    )

            live_status, _, _ = self.order_service._derive_live_tracking(order)
            if live_status == ServiceOrderStatus.CANCELLED.value:
                raise BusinessRuleViolationError(
                    f"Đơn dịch vụ '{order.order_code}' đã ở trạng thái CANCELLED, "
                    "không thể cập nhật ngày đến hạn thanh toán (PAY-04)."
                )

            if int(order.version) != int(payload.version):
                raise ConflictError(
                    f"Hồ sơ đơn '{order.order_code}' vừa được cập nhật đồng thời bởi phiên khác; "
                    "vui lòng tải lại trước khi đổi ngày đến hạn (NFR-05)."
                )

            financial = self.order_service._compute_financial_summary(order, live_status)
            prev_due = order.payment_due_date
            new_due = payload.payment_due_date
            was_overdue_before = bool(financial.is_payment_overdue)
            remaining_snap = int(financial.remaining_amount_vnd)

            try:
                updated = self.repo.update_payment_due_date_with_version_lock(
                    order_id=order.id,
                    expected_version=int(order.version),
                    new_due_date=new_due,
                )
                if not updated:
                    self.db.rollback()
                    raise ConflictError(
                        f"Hồ sơ đơn '{order.order_code}' vừa thay đổi đồng thời; vui lòng tải lại (NFR-05)."
                    )

                created_log = self.repo.create_due_date_log(
                    service_order_id=order.id,
                    previous_due_date=prev_due,
                    new_due_date=new_due,
                    was_overdue_before=was_overdue_before,
                    remaining_amount_snapshot_vnd=remaining_snap,
                    reason=payload.reason,
                    updated_by_user_id=actor_user_id,
                    updated_by_username=actor_username,
                    updated_by_role=actor_role or "",
                    idempotency_key=payload.idempotency_key,
                    created_at=now_utc,
                )

                overdue_note = (
                    " (ghi nhận đơn đã từng quá hạn trước khi sửa)"
                    if was_overdue_before
                    else ""
                )
                self.repo.add_service_order_audit_log(
                    service_order_id=order.id,
                    action=ServiceOrderAuditAction.PAYMENT_DUE_DATE_UPDATED.value,
                    previous_status=live_status,
                    new_status=live_status,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    reason=payload.reason,
                    change_summary=(
                        f"{actor_role} ({actor_username}) cập nhật ngày đến hạn thanh toán từ "
                        f"{prev_due.strftime('%d/%m/%Y')} sang {new_due.strftime('%d/%m/%Y')}{overdue_note} (PAY-04 / BR-17)."
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
                self.db.refresh(created_log)
                logger.info(
                    "PAY-04 updated payment_due_date on %s (%s -> %s) by %s (%s)",
                    order.order_code,
                    prev_due.isoformat(),
                    new_due.isoformat(),
                    actor_username,
                    actor_role,
                )
                return self._to_due_date_item(
                    created_log,
                    order.order_code,
                    format_fn=self._format_hcm,
                    idempotent_replay=False,
                )
            except ConflictError:
                raise
            except Exception as exc:
                self.db.rollback()
                logger.error(
                    "PAY-04 failed updating due date on order %s: %s",
                    order.order_code,
                    exc,
                    exc_info=True,
                )
                raise

    def create_cancellation_exception(
        self,
        order_code: str,
        payload: CreateCancellationExceptionRequest,
        *,
        actor_user_id: Optional[int],
        actor_username: str,
        actor_role: Optional[str],
    ) -> CancellationExceptionItem:
        """
        FR-008: FIN creates & approves an exceptional financial obligation attached to a CANCELLED order.
        Keeps standard receivable at 0 / NOT_APPLICABLE and never reopens the cancelled order.
        """
        self._assert_fin_write_access(actor_role)
        now_utc = self._now_utc()

        with _RECEIVABLE_LOCK:
            self.db.expire_all()
            order = self.repo.get_order_for_receivable(order_code)
            if order is None:
                raise EntityNotFoundError(
                    f"Không tìm thấy đơn dịch vụ '{order_code.strip().upper()}'."
                )

            if payload.idempotency_key:
                existing = self.repo.get_exception_by_idempotency_key(
                    service_order_id=order.id,
                    idempotency_key=payload.idempotency_key,
                )
                if existing is not None:
                    logger.info(
                        "PAY-01 idempotent cancellation exception replay %s on order %s",
                        existing.exception_code,
                        order.order_code,
                    )
                    return self._to_exception_item(
                        existing, order.order_code, idempotent_replay=True
                    )

            live_status, _, _ = self.order_service._derive_live_tracking(order)
            if live_status != ServiceOrderStatus.CANCELLED.value:
                raise BusinessRuleViolationError(
                    f"Chỉ được lập hồ sơ nghĩa vụ tài chính ngoại lệ cho đơn đã hủy (CANCELLED); "
                    f"đơn '{order.order_code}' hiện đang ở trạng thái {live_status}."
                )

            exc_code = self._generate_exception_code()
            try:
                created = self.repo.create_exception_record(
                    exception_code=exc_code,
                    service_order_id=order.id,
                    amount_vnd=int(payload.amount_vnd),
                    status=CancellationExceptionStatus.APPROVED.value,
                    reason=payload.reason,
                    reference_note=payload.reference_note,
                    approved_by_user_id=actor_user_id,
                    approved_by_username=actor_username,
                    approved_at=now_utc,
                    idempotency_key=payload.idempotency_key,
                )
                self.repo.add_service_order_audit_log(
                    service_order_id=order.id,
                    action=ServiceOrderAuditAction.FINANCE_EXCEPTION_APPROVED.value,
                    previous_status=ServiceOrderStatus.CANCELLED.value,
                    new_status=ServiceOrderStatus.CANCELLED.value,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    reason=payload.reason,
                    change_summary=(
                        f"Tài chính ({actor_username}) phê duyệt hồ sơ nghĩa vụ ngoại lệ {exc_code} "
                        f"số tiền {int(payload.amount_vnd)} VND cho đơn đã hủy {order.order_code}."
                    ),
                    created_at=now_utc,
                )
                self.db.commit()
                self.db.refresh(created)
                logger.info(
                    "PAY-01 approved cancellation financial exception %s on order %s by %s",
                    exc_code,
                    order.order_code,
                    actor_username,
                )
                return self._to_exception_item(
                    created, order.order_code, idempotent_replay=False
                )
            except Exception as exc:
                self.db.rollback()
                logger.error(
                    "Failed creating cancellation financial exception on order %s: %s",
                    order.order_code,
                    exc,
                    exc_info=True,
                )
                raise

    def get_coordination_info(
        self, order_code: str, *, actor_role: Optional[str]
    ) -> ReceivableCoordinationItem:
        """
        FR-009: Minimal operational coordination projection for DSP (FREIGHT/RENTAL) and WHS (WAREHOUSE).
        Never exposes locked amounts, quote lines, surcharges amounts, or exceptional obligations.
        """
        order = self.repo.get_order_for_receivable(order_code)
        if order is None:
            raise EntityNotFoundError(
                f"Không tìm thấy đơn dịch vụ '{order_code.strip().upper()}'."
            )

        self._assert_coordination_access(actor_role, order.service_type)
        summary, live_status = self._to_summary_row(order)

        if live_status == ServiceOrderStatus.CANCELLED.value:
            note = "Đơn dịch vụ đã hủy (CANCELLED); không phát sinh nghĩa vụ thu chuẩn."
        elif summary.pending_surcharges_count > 0:
            note = (
                f"Đơn có {summary.pending_surcharges_count} phụ phí đang chờ Quản lý phê duyệt; "
                "cần xử lý hết trước khi kết thúc dịch vụ."
            )
        elif summary.is_payment_overdue:
            note = (
                f"Đơn đã quá hạn thanh toán ({summary.payment_due_date_display}); "
                "vui lòng phối hợp thông tin tiến độ bàn giao với Bộ phận Tài chính."
            )
        else:
            note = (
                f"Trạng thái thanh toán phối hợp: {summary.payment_status}; "
                f"hạn thanh toán: {summary.payment_due_date_display} (BR-06 độc lập vận hành)."
            )

        return ReceivableCoordinationItem(
            order_code=summary.order_code,
            service_type=summary.service_type,
            order_status=summary.order_status,
            operational_status=summary.operational_status,
            snapshot_customer_name=summary.snapshot_customer_name,
            payment_status=summary.payment_status,
            payment_due_date_display=summary.payment_due_date_display,
            is_payment_overdue=summary.is_payment_overdue,
            has_pending_surcharges=summary.pending_surcharges_count > 0,
            pending_surcharges_count=summary.pending_surcharges_count,
            coordination_note=note,
        )
