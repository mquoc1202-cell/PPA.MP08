from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import html
import os
import re
import secrets
from typing import Any, Dict, List, Optional, Tuple
import uuid
from zoneinfo import ZoneInfo

import pymupdf
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.core.logging import get_logger
from src.models.customer import CustomerStatus
from src.models.quote import Quote, QuoteLine, QuoteStatus
from src.models.quote_audit import QuoteAuditAction
from src.models.quote_feedback import QuoteFeedback
from src.models.service_request import ServiceRequest, ServiceRequestStatus
from src.models.service_request_audit import ServiceRequestAuditAction
from src.repositories.quote_repo import QuoteRepository
from src.repositories.service_request_audit_repo import ServiceRequestAuditRepository
from src.repositories.service_request_repo import ServiceRequestRepository
from src.schemas.quote import (
    QuoteAuditItem,
    QuoteDetail,
    QuoteFeedbackItem,
    QuoteLineInput,
    QuoteLineOutput,
    QuoteSummaryItem,
)
from src.services.customer_service import ConcurrencyConflictError
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.service_request_service import SERVICE_LABELS, ServiceRequestService

logger = get_logger("quote_service")
HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
MAX_EVIDENCE_BYTES = 5 * 1024 * 1024  # 5 MB per NFR-07
ALLOWED_EVIDENCE_SIGNATURES = {
    ".pdf": ("application/pdf", lambda b: b.startswith(b"%PDF-")),
    ".jpg": ("image/jpeg", lambda b: b.startswith(b"\xff\xd8\xff")),
    ".jpeg": ("image/jpeg", lambda b: b.startswith(b"\xff\xd8\xff")),
    ".png": ("image/png", lambda b: b.startswith(b"\x89PNG\r\n\x1a\n")),
}
TAX_NOTICE = (
    "Giá báo giá hiển thị bằng đồng Việt Nam (VND) theo quy tắc BR-03; "
    "thuế GTGT (VAT) và nội dung hóa đơn được xử lý theo quy trình tài chính hiện hành."
)


class QuoteService:
    """
    Business logic for SAL-04 Service Quotation creation, DRAFT editing, validation,
    atomic issuance (DRAFT -> SENT + SUPERSEDED + QUOTING), and TPL-SAL-001 PDF generation.
    """

    def __init__(self, db: Session):
        self.db = db
        self.repo = QuoteRepository(db)
        self.req_repo = ServiceRequestRepository(db)
        self.req_audit_repo = ServiceRequestAuditRepository(db)
        self.intake_service = ServiceRequestIntakeService(db)

    @staticmethod
    def _to_utc(dt: datetime) -> datetime:
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)

    @classmethod
    def _format_hcm(cls, dt: Optional[datetime]) -> str:
        if dt is None:
            return ""
        local_dt = cls._to_utc(dt).astimezone(HCM_TZ)
        return f"{local_dt.strftime('%d/%m/%Y %H:%M')} (Asia/Ho_Chi_Minh)"

    @staticmethod
    def _now_hcm() -> datetime:
        return datetime.now(HCM_TZ)

    @staticmethod
    def format_vnd(amount: int) -> str:
        return f"{int(amount):,} VND".replace(",", ".")

    @classmethod
    def _compute_effective_status(cls, quote: Quote) -> Tuple[str, bool]:
        if quote.status == QuoteStatus.SENT.value:
            expiry_cutoff = datetime.combine(quote.valid_until, time(23, 59, 59), tzinfo=HCM_TZ)
            if cls._now_hcm() > expiry_cutoff:
                return "EXPIRED", True
        return quote.status, False

    def _generate_quote_code(self) -> str:
        date_part = self._now_hcm().strftime("%Y%m%d")
        for _ in range(10):
            code = f"QUO-{date_part}-{secrets.token_hex(3).upper()}"
            if self.repo.get_by_quote_code(code) is None:
                return code
        return f"QUO-{date_part}-{secrets.token_hex(4).upper()}"

    @staticmethod
    def _prepare_lines(raw_lines: List[QuoteLineInput]) -> Tuple[List[QuoteLine], int]:
        if not raw_lines:
            raise BusinessRuleViolationError("Báo giá phải có ít nhất một dòng phí (BR-03).")

        prepared: List[QuoteLine] = []
        total_amount = 0
        has_positive_line = False

        for idx, line in enumerate(raw_lines, start=1):
            desc = ServiceRequestService.sanitize_plain_text(line.description)
            unit = ServiceRequestService.sanitize_plain_text(line.unit)
            notes = ServiceRequestService.sanitize_plain_text(line.notes) or None

            if not desc or len(desc) > 300:
                raise BusinessRuleViolationError(f"Dòng #{idx}: mô tả hạng mục phí không hợp lệ (1–300 ký tự).")
            if not unit or len(unit) > 50:
                raise BusinessRuleViolationError(f"Dòng #{idx}: đơn vị tính không hợp lệ (1–50 ký tự).")

            qty = Decimal(line.quantity)
            if qty <= Decimal("0"):
                raise BusinessRuleViolationError(f"Dòng #{idx}: số lượng phải lớn hơn 0 (BR-03).")
            if line.unit_price_vnd < 0:
                raise BusinessRuleViolationError(f"Dòng #{idx}: đơn giá VND không được âm (BR-03).")

            line_amount_dec = (qty * Decimal(line.unit_price_vnd)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
            line_amount_int = int(line_amount_dec)
            if line_amount_int > 0:
                has_positive_line = True
            total_amount += line_amount_int

            prepared.append(
                QuoteLine(
                    line_order=idx,
                    description=desc,
                    unit=unit,
                    quantity=qty,
                    unit_price_vnd=int(line.unit_price_vnd),
                    line_amount_vnd=line_amount_int,
                    notes=notes,
                )
            )

        if not has_positive_line or total_amount <= 0:
            raise BusinessRuleViolationError(
                "Báo giá phải có ít nhất một dòng phí mang giá trị dương (> 0 VND) theo BR-03."
            )

        return prepared, total_amount

    def _validate_request_eligible_for_quote(self, req: ServiceRequest) -> None:
        if req.status == ServiceRequestStatus.NEW.value:
            raise BusinessRuleViolationError(
                f"Yêu cầu '{req.request_code}' đang ở trạng thái NEW; vui lòng chuyển sang CLARIFYING trước khi lập báo giá."
            )
        if req.status in {ServiceRequestStatus.CONFIRMED.value, ServiceRequestStatus.CLOSED_LOST.value}:
            raise BusinessRuleViolationError(
                f"Yêu cầu '{req.request_code}' đã ở trạng thái kết thúc ({req.status}), không thể lập hoặc phát hành báo giá."
            )
        if req.order_code or self.repo.has_accepted_quote(req.id):
            raise BusinessRuleViolationError(
                f"Yêu cầu '{req.request_code}' đã có báo giá ACCEPTED/đơn hàng chốt, không thể lập hoặc phát hành báo giá mới."
            )
        if req.customer_id is None or req.customer is None:
            raise BusinessRuleViolationError(
                f"Yêu cầu '{req.request_code}' chưa đối chiếu gắn hồ sơ khách hàng ACTIVE (SAL-01/SAL-02)."
            )
        if req.customer.status != CustomerStatus.ACTIVE.value:
            raise BusinessRuleViolationError(
                f"Khách hàng '{req.customer.customer_code}' đang ở trạng thái INACTIVE, không thể lập hoặc phát hành báo giá."
            )

    def _get_or_404(self, quote_code: str) -> Quote:
        code = (quote_code or "").strip().upper()
        quote = self.repo.get_by_quote_code(code)
        if quote is None:
            raise EntityNotFoundError(f"Không tìm thấy báo giá '{quote_code}'.")
        return quote

    def _to_summary(self, quote: Quote) -> QuoteSummaryItem:
        eff_status, is_expired = self._compute_effective_status(quote)
        return QuoteSummaryItem(
            id=quote.id,
            quote_code=quote.quote_code,
            version_number=quote.version_number,
            parent_quote_id=quote.parent_quote_id,
            parent_quote_code=quote.parent_quote.quote_code if quote.parent_quote else None,
            request_code=quote.service_request.request_code if quote.service_request else "",
            customer_code=quote.customer.customer_code if quote.customer else "",
            customer_name=quote.customer.name if quote.customer else "",
            service_type=quote.service_type,
            status=quote.status,
            effective_status=eff_status,
            is_expired=is_expired,
            total_amount_vnd=int(quote.total_amount_vnd),
            valid_until_display=quote.valid_until.strftime("%d/%m/%Y"),
            created_by_username=quote.created_by_username,
            created_at_display=self._format_hcm(quote.created_at),
        )

    @classmethod
    def _to_feedback_item(cls, fb: QuoteFeedback) -> QuoteFeedbackItem:
        return QuoteFeedbackItem(
            id=fb.id,
            outcome=fb.outcome,
            contact_channel=fb.contact_channel,
            actual_feedback_at_display=cls._format_hcm(fb.actual_feedback_at),
            recorded_at_display=cls._format_hcm(fb.created_at),
            feedback_content=fb.feedback_content,
            has_evidence=bool(fb.evidence_stored_name),
            evidence_original_name=fb.evidence_original_name,
            evidence_size_bytes=fb.evidence_size_bytes,
            recorded_by_username=fb.recorded_by_username,
        )

    def _to_detail(self, quote: Quote) -> QuoteDetail:
        summary = self._to_summary(quote)
        lines = [
            QuoteLineOutput(
                id=line.id,
                line_order=line.line_order,
                description=line.description,
                unit=line.unit,
                quantity=format(line.quantity.normalize(), "f") if isinstance(line.quantity, Decimal) else str(line.quantity),
                unit_price_vnd=int(line.unit_price_vnd),
                line_amount_vnd=int(line.line_amount_vnd),
                notes=line.notes,
            )
            for line in (quote.lines or [])
        ]
        audits = [
            QuoteAuditItem(
                id=a.id,
                action=a.action,
                previous_status=a.previous_status,
                new_status=a.new_status,
                total_amount_vnd=int(a.total_amount_vnd),
                actor_username=a.actor_username,
                change_summary=a.change_summary,
                created_at_display=self._format_hcm(a.created_at),
            )
            for a in (quote.audit_logs or [])
        ]
        req = quote.service_request
        has_accepted = bool(req and (req.order_code or self.repo.has_accepted_quote(req.id)))
        is_req_open = bool(req and req.status not in {ServiceRequestStatus.CONFIRMED.value, ServiceRequestStatus.CLOSED_LOST.value})
        can_revise = (quote.status in {QuoteStatus.SENT.value, QuoteStatus.REJECTED.value}) and is_req_open and (not has_accepted)
        can_record_feedback = (
            summary.effective_status == QuoteStatus.SENT.value
            and is_req_open
            and (not has_accepted)
            and (quote.feedback is None)
        )
        req_order_code = req.order_code if req else None
        can_confirm_order = (
            req is not None
            and not req_order_code
            and req.status not in {ServiceRequestStatus.CONFIRMED.value, ServiceRequestStatus.CLOSED_LOST.value}
            and summary.effective_status in {QuoteStatus.SENT.value, QuoteStatus.ACCEPTED.value}
        )
        history = [self._to_summary(v) for v in self.repo.list_by_request_id(quote.service_request_id)]
        return QuoteDetail(
            **summary.model_dump(),
            customer_contact_name=quote.customer.contact_name if quote.customer else "",
            customer_phone=quote.customer.phone_normalized if quote.customer else "",
            customer_email=quote.customer.email if quote.customer else None,
            scope_summary=quote.scope_summary,
            expected_schedule_summary=quote.expected_schedule_summary,
            valid_until_iso=quote.valid_until.isoformat(),
            conditions=quote.conditions,
            internal_notes=quote.internal_notes,
            tax_notice=TAX_NOTICE,
            version=quote.version,
            issued_by_username=quote.issued_by_username,
            issued_at_display=self._format_hcm(quote.issued_at) if quote.issued_at else None,
            can_revise=can_revise,
            can_record_feedback=can_record_feedback,
            can_confirm_order=can_confirm_order,
            order_code=req_order_code,
            feedback=self._to_feedback_item(quote.feedback) if quote.feedback else None,
            lines=lines,
            version_history=history,
            audit_logs=audits,
        )

    def list_request_versions(self, service_request_id: int) -> List[QuoteSummaryItem]:
        """List all quote versions for a ServiceRequest (used on SAL-02/SAL-05 request detail)."""
        return [self._to_summary(q) for q in self.repo.list_by_request_id(service_request_id)]

    def list_quotes(
        self,
        *,
        request_code: Optional[str] = None,
        service_type: Optional[str] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 15,
    ) -> Tuple[List[QuoteSummaryItem], int]:
        rows, total = self.repo.list_paginated(
            request_code=request_code,
            service_type=service_type,
            status=status,
            search=search,
            today_hcm=self._now_hcm().date(),
            page=page,
            page_size=page_size,
        )
        return [self._to_summary(q) for q in rows], total

    def get_quote_detail(self, quote_code: str) -> QuoteDetail:
        return self._to_detail(self._get_or_404(quote_code))

    def create_draft_quote(
        self,
        *,
        request_code: str,
        scope_summary: str,
        expected_schedule_summary: str,
        valid_until: date,
        conditions: str,
        internal_notes: Optional[str],
        lines: List[QuoteLineInput],
        actor_user_id: int,
        actor_username: str,
    ) -> QuoteDetail:
        code_norm = (request_code or "").strip().upper()
        req = self.req_repo.get_detail_by_code(code_norm)
        if req is None:
            raise EntityNotFoundError(f"Không tìm thấy yêu cầu dịch vụ '{request_code}'.")

        self._validate_request_eligible_for_quote(req)

        clean_scope = ServiceRequestService.sanitize_plain_text(scope_summary)
        clean_schedule = ServiceRequestService.sanitize_plain_text(expected_schedule_summary)
        clean_conditions = ServiceRequestService.sanitize_plain_text(conditions)
        clean_notes = ServiceRequestService.sanitize_plain_text(internal_notes) or None

        if len(clean_scope) < 3 or len(clean_scope) > 1000:
            raise BusinessRuleViolationError("Phạm vi công việc báo giá phải từ 3 đến 1000 ký tự.")
        if len(clean_schedule) < 3 or len(clean_schedule) > 300:
            raise BusinessRuleViolationError("Thời gian thực hiện dự kiến phải từ 3 đến 300 ký tự.")
        if len(clean_conditions) < 3 or len(clean_conditions) > 2000:
            raise BusinessRuleViolationError("Điều kiện áp dụng báo giá phải từ 3 đến 2000 ký tự.")

        prepared_lines, total_amount = self._prepare_lines(lines)
        next_ver = self.repo.get_next_version_number(req.id)
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)

        quote = Quote(
            quote_code=self._generate_quote_code(),
            service_request_id=req.id,
            customer_id=req.customer_id,
            version_number=next_ver,
            service_type=req.service_type,
            status=QuoteStatus.DRAFT.value,
            scope_summary=clean_scope,
            expected_schedule_summary=clean_schedule,
            valid_until=valid_until,
            conditions=clean_conditions,
            internal_notes=clean_notes,
            total_amount_vnd=total_amount,
            version=1,
            created_by_user_id=actor_user_id,
            created_by_username=actor_username,
            created_at=now_utc,
            updated_at=now_utc,
        )
        quote.lines.extend(prepared_lines)
        self.db.add(quote)
        self.db.flush()

        self.repo.add_audit_log(
            quote_id=quote.id,
            action=QuoteAuditAction.DRAFT_CREATED.value,
            previous_status=None,
            new_status=QuoteStatus.DRAFT.value,
            total_amount_vnd=total_amount,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            change_summary=f"Tạo bản nháp v{next_ver} cho yêu cầu {req.request_code} ({self.format_vnd(total_amount)}).",
        )
        self.db.commit()
        self.db.expire_all()
        logger.info("SAL '%s' created DRAFT quote %s (v%d) for %s", actor_username, quote.quote_code, next_ver, req.request_code)
        return self.get_quote_detail(quote.quote_code)

    def update_draft_quote(
        self,
        quote_code: str,
        *,
        version: int,
        scope_summary: str,
        expected_schedule_summary: str,
        valid_until: date,
        conditions: str,
        internal_notes: Optional[str],
        lines: List[QuoteLineInput],
        actor_user_id: int,
        actor_username: str,
    ) -> QuoteDetail:
        quote = self._get_or_404(quote_code)
        if quote.status != QuoteStatus.DRAFT.value:
            raise BusinessRuleViolationError(
                f"Chỉ báo giá ở trạng thái DRAFT mới được chỉnh sửa; báo giá '{quote.quote_code}' đang ở trạng thái {quote.status}."
            )
        if quote.version != version:
            raise ConcurrencyConflictError(
                "Báo giá nháp vừa được cập nhật ở phiên làm việc khác. Vui lòng tải lại trước khi lưu."
            )

        clean_scope = ServiceRequestService.sanitize_plain_text(scope_summary)
        clean_schedule = ServiceRequestService.sanitize_plain_text(expected_schedule_summary)
        clean_conditions = ServiceRequestService.sanitize_plain_text(conditions)
        clean_notes = ServiceRequestService.sanitize_plain_text(internal_notes) or None

        if len(clean_scope) < 3 or len(clean_scope) > 1000:
            raise BusinessRuleViolationError("Phạm vi công việc báo giá phải từ 3 đến 1000 ký tự.")
        if len(clean_schedule) < 3 or len(clean_schedule) > 300:
            raise BusinessRuleViolationError("Thời gian thực hiện dự kiến phải từ 3 đến 300 ký tự.")
        if len(clean_conditions) < 3 or len(clean_conditions) > 2000:
            raise BusinessRuleViolationError("Điều kiện áp dụng báo giá phải từ 3 đến 2000 ký tự.")

        prepared_lines, total_amount = self._prepare_lines(lines)
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)

        ok = self.repo.update_with_version_lock(
            quote.id,
            version,
            {
                "scope_summary": clean_scope,
                "expected_schedule_summary": clean_schedule,
                "valid_until": valid_until,
                "conditions": clean_conditions,
                "internal_notes": clean_notes,
                "total_amount_vnd": total_amount,
                "updated_at": now_utc,
            },
        )
        if not ok:
            self.db.rollback()
            raise ConcurrencyConflictError("Xung đột phiên bản khi cập nhật báo giá nháp.")

        quote.lines.clear()
        self.db.flush()
        quote.lines.extend(prepared_lines)

        self.repo.add_audit_log(
            quote_id=quote.id,
            action=QuoteAuditAction.DRAFT_UPDATED.value,
            previous_status=QuoteStatus.DRAFT.value,
            new_status=QuoteStatus.DRAFT.value,
            total_amount_vnd=total_amount,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            change_summary=f"Cập nhật bản nháp ({len(prepared_lines)} dòng phí, tổng {self.format_vnd(total_amount)}).",
        )
        self.db.commit()
        self.db.expire_all()
        return self.get_quote_detail(quote.quote_code)

    def issue_quote(
        self,
        quote_code: str,
        *,
        version: int,
        actor_user_id: int,
        actor_username: str,
    ) -> QuoteDetail:
        """
        SAL-04 US2: Validate completeness, ACTIVE customer, BR-03 totals, and BR-04 non-expired valid_until,
        then atomically transition DRAFT -> SENT, supersede prior SENT quotes, and move request to QUOTING.
        """
        quote = self._get_or_404(quote_code)
        if quote.status != QuoteStatus.DRAFT.value:
            raise BusinessRuleViolationError(
                f"Chỉ được phát hành báo giá từ trạng thái DRAFT; trạng thái hiện tại là {quote.status}."
            )
        if quote.version != version:
            raise ConcurrencyConflictError("Báo giá nháp đã bị thay đổi trước khi phát hành. Vui lòng tải lại.")

        req = self.req_repo.get_detail_by_code(quote.service_request.request_code) if quote.service_request else None
        if req is None:
            raise EntityNotFoundError("Không tìm thấy yêu cầu dịch vụ nguồn của báo giá.")

        self._validate_request_eligible_for_quote(req)

        # Ensure full service details exist before issuing quote (SAL-02 / BR-02 / SAL-04 AC3)
        effective_details = self.intake_service._compute_effective_details(req)
        self.intake_service._validate_effective_completeness(req.service_type, effective_details, req.lot_lines or [])

        # Re-validate BR-03 line invariants
        if not quote.lines or int(quote.total_amount_vnd) <= 0:
            raise BusinessRuleViolationError("Báo giá chưa có dòng phí hợp lệ (> 0 VND) để phát hành (BR-03).")

        # Ensure valid_until is today or future in Asia/Ho_Chi_Minh (valid until 23:59:59 per BR-04)
        today_hcm = self._now_hcm().date()
        if quote.valid_until < today_hcm:
            raise BusinessRuleViolationError(
                f"Ngày hết hiệu lực ({quote.valid_until.strftime('%d/%m/%Y')}) đã qua; vui lòng gia hạn trên bản nháp trước khi phát hành (BR-04)."
            )

        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        superseded_count = self.repo.supersede_active_sent_quotes(
            service_request_id=req.id,
            exclude_quote_id=quote.id,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            now_utc=now_utc,
        )

        ok = self.repo.update_with_version_lock(
            quote.id,
            version,
            {
                "status": QuoteStatus.SENT.value,
                "issued_by_user_id": actor_user_id,
                "issued_by_username": actor_username,
                "issued_at": now_utc,
                "updated_at": now_utc,
            },
        )
        if not ok:
            self.db.rollback()
            raise ConcurrencyConflictError("Xung đột phiên bản khi phát hành báo giá.")

        if req.status == ServiceRequestStatus.CLARIFYING.value:
            prev_req_status = req.status
            req_ok = self.req_repo.update_with_version_lock(
                req.id,
                req.version,
                {
                    "status": ServiceRequestStatus.QUOTING.value,
                    "assigned_user_id": actor_user_id,
                    "updated_at": now_utc,
                },
            )
            if not req_ok:
                self.db.rollback()
                raise ConcurrencyConflictError("Trạng thái yêu cầu vừa thay đổi đồng thời trong lúc phát hành.")
            self.req_audit_repo.add_audit_log(
                service_request_id=req.id,
                action=ServiceRequestAuditAction.STATUS_CHANGED.value,
                previous_status=prev_req_status,
                new_status=ServiceRequestStatus.QUOTING.value,
                actor_user_id=actor_user_id,
                actor_username=actor_username,
                change_summary=f"Phát hành báo giá {quote.quote_code} (v{quote.version_number}) chuyển yêu cầu sang QUOTING.",
            )

        self.repo.add_audit_log(
            quote_id=quote.id,
            action=QuoteAuditAction.ISSUED.value,
            previous_status=QuoteStatus.DRAFT.value,
            new_status=QuoteStatus.SENT.value,
            total_amount_vnd=int(quote.total_amount_vnd),
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            change_summary=(
                f"Phát hành báo giá SENT (thay thế {superseded_count} bản SENT cũ)"
                if superseded_count
                else "Phát hành báo giá SENT cho khách hàng."
            ),
        )
        self.db.commit()
        self.db.expire_all()
        logger.info("SAL '%s' issued quote %s -> SENT", actor_username, quote.quote_code)
        return self.get_quote_detail(quote.quote_code)

    def render_quote_pdf_bytes(self, quote_code: str) -> Tuple[bytes, str]:
        """
        SAL-04 US3: Render TPL-SAL-001 printable UTF-8 PDF bytes in memory using PyMuPDF.
        """
        detail = self.get_quote_detail(quote_code)
        service_label = SERVICE_LABELS.get(detail.service_type, detail.service_type)

        rows_html = "".join(
            f"""
            <tr>
                <td style="text-align:center;border:1px solid #cbd5e1;padding:6px;">{line.line_order}</td>
                <td style="border:1px solid #cbd5e1;padding:6px;">{html.escape(line.description)}{f'<br/><span style="color:#64748b;font-size:9pt;">{html.escape(line.notes)}</span>' if line.notes else ''}</td>
                <td style="text-align:center;border:1px solid #cbd5e1;padding:6px;">{html.escape(line.unit)}</td>
                <td style="text-align:right;border:1px solid #cbd5e1;padding:6px;">{html.escape(line.quantity)}</td>
                <td style="text-align:right;border:1px solid #cbd5e1;padding:6px;">{html.escape(self.format_vnd(line.unit_price_vnd))}</td>
                <td style="text-align:right;border:1px solid #cbd5e1;padding:6px;font-weight:bold;">{html.escape(self.format_vnd(line.line_amount_vnd))}</td>
            </tr>
            """
            for line in detail.lines
        )

        html_doc = f"""
        <div style="font-family:sans-serif;font-size:10.5pt;color:#0f172a;line-height:1.45;">
            <div style="border-bottom:2px solid #1c69d4;padding-bottom:8px;margin-bottom:12px;">
                <div style="font-size:9pt;color:#1c69d4;font-weight:bold;letter-spacing:0.5px;">FREIGHT ERP • TPL-SAL-001</div>
                <h1 style="margin:2px 0 4px 0;font-size:16pt;color:#1a2129;">BÁO GIÁ DỊCH VỤ ({html.escape(detail.quote_code)} — Phiên bản v{detail.version_number})</h1>
                <div style="font-size:9.5pt;color:#475569;">
                    Yêu cầu: <strong>{html.escape(detail.request_code)}</strong> |
                    Dịch vụ: <strong>{html.escape(service_label)}</strong> |
                    Trạng thái: <strong>{html.escape(detail.effective_status)}</strong>
                </div>
            </div>

            <div style="margin-bottom:10px;background:#f8fafc;border:1px solid #cbd5e1;padding:8px;">
                <div><strong>Khách hàng:</strong> {html.escape(detail.customer_name)} ({html.escape(detail.customer_code)})</div>
                <div><strong>Người liên hệ:</strong> {html.escape(detail.customer_contact_name)} | <strong>Điện thoại:</strong> {html.escape(detail.customer_phone)}</div>
                <div><strong>Phạm vi dịch vụ:</strong> {html.escape(detail.scope_summary)}</div>
                <div><strong>Thời gian thực hiện dự kiến:</strong> {html.escape(detail.expected_schedule_summary)}</div>
                <div><strong>Hạn hiệu lực báo giá:</strong> 23:59:59 ngày {html.escape(detail.valid_until_display)} (Asia/Ho_Chi_Minh)</div>
            </div>

            <table style="width:100%;border-collapse:collapse;margin-bottom:12px;font-size:9.5pt;">
                <thead>
                    <tr style="background:#e2e8f0;">
                        <th style="border:1px solid #cbd5e1;padding:6px;width:6%;">STT</th>
                        <th style="border:1px solid #cbd5e1;padding:6px;width:36%;">Hạng mục phí</th>
                        <th style="border:1px solid #cbd5e1;padding:6px;width:12%;">ĐVT</th>
                        <th style="border:1px solid #cbd5e1;padding:6px;width:12%;text-align:right;">Số lượng</th>
                        <th style="border:1px solid #cbd5e1;padding:6px;width:17%;text-align:right;">Đơn giá</th>
                        <th style="border:1px solid #cbd5e1;padding:6px;width:17%;text-align:right;">Thành tiền</th>
                    </tr>
                </thead>
                <tbody>
                    {rows_html}
                    <tr style="background:#f1f5f9;">
                        <td colspan="5" style="border:1px solid #cbd5e1;padding:8px;text-align:right;font-weight:bold;">TỔNG GIÁ TRỊ BÁO GIÁ (VND):</td>
                        <td style="border:1px solid #cbd5e1;padding:8px;text-align:right;font-weight:bold;color:#1c69d4;">{html.escape(self.format_vnd(detail.total_amount_vnd))}</td>
                    </tr>
                </tbody>
            </table>

            <div style="margin-bottom:8px;">
                <strong>Điều kiện áp dụng:</strong><br/>
                <span>{html.escape(detail.conditions)}</span>
            </div>
            <div style="font-size:9pt;color:#475569;border-top:1px solid #cbd5e1;padding-top:6px;">
                {html.escape(detail.tax_notice)}
            </div>
        </div>
        """

        pdf_doc = pymupdf.open()
        page = pdf_doc.new_page(width=595, height=842)
        page.insert_htmlbox(pymupdf.Rect(36, 36, 559, 806), html_doc)
        pdf_bytes = pdf_doc.tobytes()
        pdf_doc.close()

        filename = f"BaoGia_{detail.quote_code}_v{detail.version_number}.pdf"
        return pdf_bytes, filename

    @staticmethod
    def _upload_dir() -> str:
        return os.getenv("QUOTE_FEEDBACK_UPLOAD_DIR") or settings.QUOTE_FEEDBACK_UPLOAD_DIR

    @staticmethod
    def _sanitize_original_filename(filename: Optional[str]) -> str:
        base = os.path.basename(filename or "").strip()
        cleaned = re.sub(r"[^a-zA-Z0-9_.\-]", "_", base)
        return cleaned[:200] or "evidence"

    @classmethod
    def _validate_evidence_payload(
        cls, filename: Optional[str], content: Optional[bytes]
    ) -> Optional[Tuple[str, str, str, bytes]]:
        if content is None or (len(content) == 0 and not (filename or "").strip()):
            return None
        if len(content) == 0:
            raise BusinessRuleViolationError("Tệp bằng chứng đính kèm bị rỗng (NFR-07).")
        if len(content) > MAX_EVIDENCE_BYTES:
            raise BusinessRuleViolationError("Tệp bằng chứng vượt quá dung lượng tối đa 5 MB (NFR-07).")

        safe_orig = cls._sanitize_original_filename(filename)
        _, ext = os.path.splitext(safe_orig.lower())
        rule = ALLOWED_EVIDENCE_SIGNATURES.get(ext)
        if rule is None:
            raise BusinessRuleViolationError("Tệp bằng chứng chỉ chấp nhận định dạng PDF, JPG hoặc PNG (NFR-07).")

        canonical_mime, sig_checker = rule
        if not sig_checker(content):
            raise BusinessRuleViolationError(
                "Nội dung tệp bằng chứng không khớp định dạng PDF/JPG/PNG hợp lệ (NFR-07)."
            )
        stored_name = f"{uuid.uuid4().hex}{ext}"
        return safe_orig, stored_name, canonical_mime, content

    @staticmethod
    def _parse_actual_feedback_at(raw_val: Optional[str]) -> datetime:
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        text = (raw_val or "").strip()
        if not text:
            return now_utc
        try:
            dt = datetime.fromisoformat(text.replace(" ", "T"))
        except ValueError as exc:
            raise BusinessRuleViolationError("Thời điểm phản hồi thực tế không đúng định dạng ngày giờ.") from exc
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=HCM_TZ)
        dt_utc = dt.astimezone(timezone.utc).replace(tzinfo=None)
        if dt_utc > now_utc + timedelta(seconds=60):
            raise BusinessRuleViolationError(
                "Thời điểm phản hồi thực tế không được nằm ở tương lai (Asia/Ho_Chi_Minh)."
            )
        return dt_utc

    def revise_quote(
        self,
        source_quote_code: str,
        *,
        actor_user_id: int,
        actor_username: str,
    ) -> QuoteDetail:
        """
        SAL-05 US1: Clone an immutable SENT/REJECTED/EXPIRED quote into a new linked DRAFT version.
        Blocks revision once an ACCEPTED quote or confirmed order already exists on the request.
        """
        source = self._get_or_404(source_quote_code)
        if source.status not in {QuoteStatus.SENT.value, QuoteStatus.REJECTED.value}:
            raise BusinessRuleViolationError(
                f"Chỉ được tạo phiên bản nháp mới từ báo giá SENT, REJECTED hoặc EXPIRED; trạng thái nguồn hiện tại là {source.status}."
            )

        req = self.req_repo.get_detail_by_code(source.service_request.request_code) if source.service_request else None
        if req is None:
            raise EntityNotFoundError("Không tìm thấy yêu cầu dịch vụ nguồn của báo giá.")

        self._validate_request_eligible_for_quote(req)

        next_ver = self.repo.get_next_version_number(req.id)
        today_hcm = self._now_hcm().date()
        new_valid_until = source.valid_until if source.valid_until >= today_hcm else (today_hcm + timedelta(days=7))
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)

        cloned = Quote(
            quote_code=self._generate_quote_code(),
            service_request_id=req.id,
            customer_id=req.customer_id,
            version_number=next_ver,
            service_type=source.service_type,
            status=QuoteStatus.DRAFT.value,
            scope_summary=source.scope_summary,
            expected_schedule_summary=source.expected_schedule_summary,
            valid_until=new_valid_until,
            conditions=source.conditions,
            internal_notes=source.internal_notes,
            total_amount_vnd=int(source.total_amount_vnd),
            version=1,
            created_by_user_id=actor_user_id,
            created_by_username=actor_username,
            parent_quote_id=source.id,
            created_at=now_utc,
            updated_at=now_utc,
        )
        for line in source.lines or []:
            cloned.lines.append(
                QuoteLine(
                    line_order=line.line_order,
                    description=line.description,
                    unit=line.unit,
                    quantity=line.quantity,
                    unit_price_vnd=int(line.unit_price_vnd),
                    line_amount_vnd=int(line.line_amount_vnd),
                    notes=line.notes,
                )
            )
        self.db.add(cloned)
        self.db.flush()

        self.repo.add_audit_log(
            quote_id=cloned.id,
            action=QuoteAuditAction.DRAFT_CREATED.value,
            previous_status=None,
            new_status=QuoteStatus.DRAFT.value,
            total_amount_vnd=int(cloned.total_amount_vnd),
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            change_summary=(
                f"Khởi tạo bản nháp v{next_ver} kế thừa từ {source.quote_code} (v{source.version_number})."
            ),
        )
        self.db.commit()
        self.db.expire_all()
        logger.info(
            "SAL '%s' cloned quote %s (v%d) -> DRAFT %s (v%d)",
            actor_username,
            source.quote_code,
            source.version_number,
            cloned.quote_code,
            next_ver,
        )
        return self.get_quote_detail(cloned.quote_code)

    def record_feedback(
        self,
        quote_code: str,
        *,
        outcome: str,
        contact_channel: str,
        actual_feedback_at: Optional[str],
        feedback_content: Optional[str],
        version: int,
        evidence_filename: Optional[str] = None,
        evidence_bytes: Optional[bytes] = None,
        actor_user_id: int,
        actor_username: str,
    ) -> QuoteDetail:
        """
        SAL-05 US2: Enforce BR-04 strictly (only unexpired, un-superseded SENT quotes can be ACCEPTED/REJECTED)
        and validate NFR-07 evidence file signatures before persisting feedback.
        """
        clean_outcome = (outcome or "").strip().upper()
        if clean_outcome not in {QuoteStatus.ACCEPTED.value, QuoteStatus.REJECTED.value}:
            raise BusinessRuleViolationError("Kết quả phản hồi chỉ nhận ACCEPTED hoặc REJECTED.")

        clean_channel = (contact_channel or "").strip().upper()
        if clean_channel not in {"PHONE", "EMAIL", "MEETING", "OTHER"}:
            raise BusinessRuleViolationError("Kênh liên hệ phản hồi không hợp lệ (PHONE/EMAIL/MEETING/OTHER).")

        quote = self._get_or_404(quote_code)
        eff_status, is_expired = self._compute_effective_status(quote)
        if quote.status != QuoteStatus.SENT.value:
            raise BusinessRuleViolationError(
                f"Chỉ báo giá đang ở trạng thái SENT mới được ghi nhận phản hồi; trạng thái hiện tại là {quote.status} (BR-04)."
            )
        if is_expired or eff_status == "EXPIRED":
            raise BusinessRuleViolationError(
                f"Báo giá '{quote.quote_code}' đã quá hạn hiệu lực ({quote.valid_until.strftime('%d/%m/%Y')} 23:59:59 Asia/Ho_Chi_Minh), không thể chấp thuận hoặc từ chối (BR-04)."
            )
        if quote.feedback is not None:
            raise BusinessRuleViolationError("Báo giá này đã được ghi nhận phản hồi trước đó.")
        if quote.version != version:
            raise ConcurrencyConflictError("Trạng thái báo giá vừa thay đổi đồng thời. Vui lòng tải lại trang.")

        req = self.req_repo.get_detail_by_code(quote.service_request.request_code) if quote.service_request else None
        if req is None:
            raise EntityNotFoundError("Không tìm thấy yêu cầu dịch vụ nguồn.")

        if clean_outcome == QuoteStatus.ACCEPTED.value:
            self._validate_request_eligible_for_quote(req)
        elif req.order_code or self.repo.has_accepted_quote(req.id):
            raise BusinessRuleViolationError("Yêu cầu đã có báo giá ACCEPTED/đơn chốt, không thể ghi phản hồi thêm.")

        actual_dt = self._parse_actual_feedback_at(actual_feedback_at)
        clean_content = ServiceRequestService.sanitize_plain_text(feedback_content) or None
        if clean_content and len(clean_content) > 2000:
            raise BusinessRuleViolationError("Nội dung phản hồi không được vượt quá 2000 ký tự.")

        parsed_evidence = self._validate_evidence_payload(evidence_filename, evidence_bytes)
        if not clean_content and parsed_evidence is None:
            raise BusinessRuleViolationError(
                "Vui lòng nhập nội dung phản hồi hoặc đính kèm tệp bằng chứng hợp lệ (PDF/JPG/PNG)."
            )
        if clean_content and len(clean_content) < 3 and parsed_evidence is None:
            raise BusinessRuleViolationError("Nội dung phản hồi tối thiểu 3 ký tự nếu không đính kèm tệp bằng chứng.")

        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        ok = self.repo.transition_sent_with_version_lock(
            quote.id,
            version,
            {"status": clean_outcome, "updated_at": now_utc},
        )
        if not ok:
            self.db.rollback()
            raise ConcurrencyConflictError("Xung đột phiên bản khi ghi nhận phản hồi báo giá.")

        written_path: Optional[str] = None
        orig_name: Optional[str] = None
        stored_name: Optional[str] = None
        mime_type: Optional[str] = None
        size_bytes: Optional[int] = None

        try:
            if parsed_evidence is not None:
                orig_name, stored_name, mime_type, raw_bytes = parsed_evidence
                upload_dir = self._upload_dir()
                os.makedirs(upload_dir, exist_ok=True)
                written_path = os.path.join(upload_dir, stored_name)
                with open(written_path, "wb") as f:
                    f.write(raw_bytes)
                size_bytes = len(raw_bytes)

            self.repo.add_feedback(
                quote_id=quote.id,
                outcome=clean_outcome,
                contact_channel=clean_channel,
                actual_feedback_at=actual_dt,
                feedback_content=clean_content,
                evidence_original_name=orig_name,
                evidence_stored_name=stored_name,
                evidence_content_type=mime_type,
                evidence_size_bytes=size_bytes,
                recorded_by_user_id=actor_user_id,
                recorded_by_username=actor_username,
            )

            audit_action = (
                QuoteAuditAction.ACCEPTED.value
                if clean_outcome == QuoteStatus.ACCEPTED.value
                else QuoteAuditAction.REJECTED.value
            )
            self.repo.add_audit_log(
                quote_id=quote.id,
                action=audit_action,
                previous_status=QuoteStatus.SENT.value,
                new_status=clean_outcome,
                total_amount_vnd=int(quote.total_amount_vnd),
                actor_user_id=actor_user_id,
                actor_username=actor_username,
                change_summary=f"Ghi nhận phản hồi khách hàng ({clean_channel}): {clean_outcome}.",
            )
            self.db.commit()
            self.db.expire_all()
        except Exception:
            self.db.rollback()
            if written_path and os.path.exists(written_path):
                try:
                    os.remove(written_path)
                except OSError:
                    pass
            raise

        logger.info("SAL '%s' recorded feedback %s on quote %s", actor_username, clean_outcome, quote.quote_code)
        return self.get_quote_detail(quote.quote_code)

    def get_feedback_evidence_file(self, quote_code: str) -> Tuple[bytes, str, str]:
        """Load evidence bytes from private storage directory for authorized roles (NFR-07)."""
        quote = self._get_or_404(quote_code)
        fb = quote.feedback
        if fb is None or not fb.evidence_stored_name:
            raise EntityNotFoundError(f"Báo giá '{quote.quote_code}' chưa có tệp bằng chứng phản hồi.")

        safe_stored = os.path.basename(fb.evidence_stored_name)
        full_path = os.path.join(self._upload_dir(), safe_stored)
        if not os.path.isfile(full_path):
            raise EntityNotFoundError("Không tìm thấy tệp bằng chứng trên hệ thống lưu trữ.")

        with open(full_path, "rb") as f:
            data = f.read()
        return (
            data,
            fb.evidence_original_name or safe_stored,
            fb.evidence_content_type or "application/octet-stream",
        )
