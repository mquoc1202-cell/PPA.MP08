from datetime import date
import math
from typing import Dict, Optional
import uuid

from fastapi import APIRouter, Depends, Form, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import BusinessRuleViolationError, ConflictError, EntityNotFoundError
from src.core.security import apply_no_cache_headers, require_role
from src.core.templates import templates
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.payment_receivable import (
    CreateCancellationExceptionRequest,
    UpdatePaymentDueDateRequest,
)
from src.services.receivable_service import ReceivableService

router = APIRouter(tags=["Payment Receivables Web SSR (PAY-01)"])

_FULL_READ_ROLES = [
    UserRole.FIN.value,
    UserRole.SAL.value,
    UserRole.MGR.value,
]
_COORDINATION_ROLES = [
    UserRole.FIN.value,
    UserRole.SAL.value,
    UserRole.MGR.value,
    UserRole.DSP.value,
    UserRole.WHS.value,
]


def _get_receivable_service(db: Session = Depends(get_db)) -> ReceivableService:
    return ReceivableService(db)


@router.get("/finance/receivables", response_class=HTMLResponse)
def finance_receivables_list_view(
    request: Request,
    customer_id: Optional[str] = Query(default=None),
    service_type: Optional[str] = Query(default=None),
    payment_status: Optional[str] = Query(default=None),
    order_status: Optional[str] = Query(default=None),
    due_date_from: Optional[str] = Query(default=None),
    due_date_to: Optional[str] = Query(default=None),
    overdue_status: Optional[str] = Query(default=None),
    include_cancelled: bool = Query(default=False),
    search: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    current_user: UserSession = Depends(require_role(_FULL_READ_ROLES)),
    service: ReceivableService = Depends(_get_receivable_service),
):
    page_size = 15
    error_message: Optional[str] = None
    parsed_cust_id: Optional[int] = None
    if customer_id and customer_id.strip():
        try:
            parsed_cust_id = int(customer_id.strip())
        except ValueError:
            error_message = "Mã định danh khách hàng lọc không hợp lệ."

    parsed_from: Optional[date] = None
    if due_date_from and due_date_from.strip():
        try:
            parsed_from = date.fromisoformat(due_date_from.strip())
        except ValueError:
            error_message = "Ngày bắt đầu hạn thanh toán không đúng định dạng YYYY-MM-DD."

    parsed_to: Optional[date] = None
    if due_date_to and due_date_to.strip():
        try:
            parsed_to = date.fromisoformat(due_date_to.strip())
        except ValueError:
            error_message = "Ngày kết thúc hạn thanh toán không đúng định dạng YYYY-MM-DD."

    overdue_norm = overdue_status.strip().upper() if overdue_status and overdue_status.strip() else ""
    overdue_only: Optional[bool] = None
    if overdue_norm == "OVERDUE":
        overdue_only = True
    elif overdue_norm == "NOT_OVERDUE":
        overdue_only = False

    filter_customers = service.list_filter_customers(actor_role=current_user.role)
    if error_message is None:
        try:
            items, totals, total = service.list_receivables(
                actor_role=current_user.role,
                customer_id=parsed_cust_id,
                service_type=service_type,
                payment_status=payment_status,
                order_status=order_status,
                due_date_from=parsed_from,
                due_date_to=parsed_to,
                overdue_only=overdue_only,
                include_cancelled=include_cancelled,
                search=search,
                page=page,
                page_size=page_size,
            )
        except BusinessRuleViolationError as exc:
            error_message = exc.message
            items, totals, total = service.list_receivables(
                actor_role=current_user.role,
                include_cancelled=include_cancelled,
                page=1,
                page_size=0,
            )
    else:
        items, totals, total = service.list_receivables(
            actor_role=current_user.role,
            include_cancelled=include_cancelled,
            page=1,
            page_size=0,
        )

    total_pages = max(1, math.ceil(total / page_size)) if total else 1
    http_status = status.HTTP_400_BAD_REQUEST if error_message else status.HTTP_200_OK
    resp = templates.TemplateResponse(
        request=request,
        name="finance/receivables/list.html",
        context={
            "active_tab": "finance_receivables",
            "current_user": current_user,
            "items": items,
            "totals": totals,
            "total_items": total,
            "page": page,
            "total_pages": total_pages,
            "filter_customers": filter_customers,
            "filter_customer_id": str(parsed_cust_id) if parsed_cust_id else (customer_id or ""),
            "filter_service_type": service_type or "",
            "filter_payment_status": payment_status or "",
            "filter_order_status": order_status or "",
            "filter_due_date_from": due_date_from or "",
            "filter_due_date_to": due_date_to or "",
            "filter_overdue_status": overdue_norm,
            "filter_include_cancelled": include_cancelled,
            "filter_search": search or "",
            "error_message": error_message,
        },
        status_code=http_status,
    )
    apply_no_cache_headers(resp)
    return resp


def _render_detail_response(
    request: Request,
    *,
    service: ReceivableService,
    current_user: UserSession,
    order_code: str,
    http_status: int = status.HTTP_200_OK,
    success_message: Optional[str] = None,
    error_message: Optional[str] = None,
    exc_form_data: Optional[Dict[str, str]] = None,
    payment_form_data: Optional[Dict[str, str]] = None,
    reversal_form_data: Optional[Dict[str, str]] = None,
    due_date_form_data: Optional[Dict[str, str]] = None,
) -> HTMLResponse:
    try:
        detail = service.get_receivable_detail(
            order_code, actor_role=current_user.role
        )
    except EntityNotFoundError as exc:
        r404 = templates.TemplateResponse(
            request=request,
            name="error/404.html",
            context={"current_user": current_user, "error": exc.message},
            status_code=status.HTTP_404_NOT_FOUND,
        )
        apply_no_cache_headers(r404)
        return r404

    resolved_form = dict(exc_form_data or {})
    if not resolved_form.get("idempotency_key"):
        resolved_form["idempotency_key"] = uuid.uuid4().hex

    resolved_pay_form = dict(payment_form_data or {})
    if not resolved_pay_form.get("idempotency_key"):
        resolved_pay_form["idempotency_key"] = uuid.uuid4().hex
    if not resolved_pay_form.get("payment_method"):
        resolved_pay_form["payment_method"] = "BANK_TRANSFER"
    if not resolved_pay_form.get("actual_paid_at"):
        resolved_pay_form["actual_paid_at"] = service.quote_service._now_hcm().strftime(
            "%Y-%m-%dT%H:%M"
        )

    resolved_rev_form = dict(reversal_form_data or {})
    if not resolved_rev_form.get("idempotency_key"):
        resolved_rev_form["idempotency_key"] = uuid.uuid4().hex

    resolved_due_form = dict(due_date_form_data or {})
    if not resolved_due_form.get("idempotency_key"):
        resolved_due_form["idempotency_key"] = uuid.uuid4().hex
    if not resolved_due_form.get("payment_due_date"):
        resolved_due_form["payment_due_date"] = detail.payment_due_date_iso
    resolved_due_form["version"] = str(detail.version)

    resp = templates.TemplateResponse(
        request=request,
        name="finance/receivables/detail.html",
        context={
            "active_tab": "finance_receivables",
            "current_user": current_user,
            "detail": detail,
            "exc_form_data": resolved_form,
            "payment_form_data": resolved_pay_form,
            "reversal_form_data": resolved_rev_form,
            "due_date_form_data": resolved_due_form,
            "success_message": success_message,
            "error_message": error_message,
        },
        status_code=http_status,
    )
    apply_no_cache_headers(resp)
    return resp


@router.get("/finance/receivables/{order_code}", response_class=HTMLResponse)
def finance_receivables_detail_view(
    request: Request,
    order_code: str,
    exception_added: Optional[str] = Query(default=None),
    payment_recorded: Optional[str] = Query(default=None),
    payment_reversed: Optional[str] = Query(default=None),
    due_date_updated: Optional[str] = Query(default=None),
    tx: Optional[str] = Query(default=None),
    replay: Optional[str] = Query(default=None),
    current_user: UserSession = Depends(require_role(_FULL_READ_ROLES)),
    service: ReceivableService = Depends(_get_receivable_service),
):
    success_message = None
    if due_date_updated and replay:
        success_message = "Thay đổi ngày đến hạn đã được ghi nhận trước đó (idempotent replay NFR-05)."
    elif due_date_updated:
        success_message = "Đã cập nhật ngày đến hạn thanh toán thành công và ghi nhật ký kiểm toán (BR-17)."
    elif payment_reversed and replay:
        success_message = (
            f"Giao dịch đảo {tx or ''} đã được ghi nhận trước đó (idempotent replay NFR-05)."
        ).strip()
    elif payment_reversed:
        success_message = (
            f"Đã đảo toàn phần khoản thu và tạo bản ghi đính chính {tx or ''} (đính chính sổ sách nội bộ, không hoàn tiền ngân hàng)."
        ).strip()
    elif payment_recorded and replay:
        success_message = (
            f"Giao dịch thu tiền {tx or ''} đã được ghi nhận trước đó (idempotent replay NFR-05)."
        ).strip()
    elif payment_recorded:
        success_message = (
            f"Đã ghi nhận giao dịch thu tiền {tx or ''} (POSTED) thành công và cập nhật số dư phải thu."
        ).strip()
    elif exception_added and replay:
        success_message = "Hồ sơ nghĩa vụ ngoại lệ đã được ghi nhận trước đó (idempotent replay NFR-05)."
    elif exception_added:
        success_message = "Đã phê duyệt và ghi nhận hồ sơ nghĩa vụ tài chính ngoại lệ cho đơn hủy."

    return _render_detail_response(
        request,
        service=service,
        current_user=current_user,
        order_code=order_code.strip().upper(),
        success_message=success_message,
    )


@router.post("/finance/receivables/{order_code}/exceptions", response_class=HTMLResponse)
def finance_receivables_create_exception_submit(
    request: Request,
    order_code: str,
    amount_vnd: str = Form(""),
    reason: str = Form(""),
    reference_note: Optional[str] = Form(default=""),
    idempotency_key: Optional[str] = Form(default=None),
    current_user: UserSession = Depends(require_role([UserRole.FIN.value])),
    service: ReceivableService = Depends(_get_receivable_service),
):
    code_norm = order_code.strip().upper()
    preserved: Dict[str, str] = {
        "amount_vnd": amount_vnd,
        "reason": reason,
        "reference_note": reference_note or "",
        "idempotency_key": idempotency_key or uuid.uuid4().hex,
    }
    try:
        try:
            parsed_amount = int(amount_vnd.strip())
        except ValueError as exc:
            raise BusinessRuleViolationError(
                "Số tiền nghĩa vụ ngoại lệ phải là số nguyên dương VND (> 0)."
            ) from exc

        req_payload = CreateCancellationExceptionRequest(
            amount_vnd=parsed_amount,
            reason=reason,
            reference_note=reference_note or None,
            idempotency_key=idempotency_key,
        )
        created = service.create_cancellation_exception(
            code_norm,
            req_payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except ValidationError as exc:
        return _render_detail_response(
            request,
            service=service,
            current_user=current_user,
            order_code=code_norm,
            http_status=status.HTTP_400_BAD_REQUEST,
            error_message=exc.errors()[0].get(
                "msg", "Dữ liệu hồ sơ nghĩa vụ ngoại lệ chưa hợp lệ."
            ),
            exc_form_data=preserved,
        )
    except BusinessRuleViolationError as exc:
        return _render_detail_response(
            request,
            service=service,
            current_user=current_user,
            order_code=code_norm,
            http_status=status.HTTP_400_BAD_REQUEST,
            error_message=exc.message,
            exc_form_data=preserved,
        )

    redirect_url = f"/finance/receivables/{code_norm}?exception_added=1"
    if created.idempotent_replay:
        redirect_url += "&replay=1"
    return RedirectResponse(url=redirect_url, status_code=status.HTTP_303_SEE_OTHER)


@router.post("/finance/receivables/{order_code}/due-date", response_class=HTMLResponse)
def finance_receivables_update_due_date_submit(
    request: Request,
    order_code: str,
    payment_due_date: str = Form(""),
    reason: str = Form(""),
    version: str = Form("1"),
    idempotency_key: Optional[str] = Form(default=None),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.FIN.value])),
    service: ReceivableService = Depends(_get_receivable_service),
):
    code_norm = order_code.strip().upper()
    preserved: Dict[str, str] = {
        "payment_due_date": payment_due_date,
        "reason": reason,
        "idempotency_key": idempotency_key or uuid.uuid4().hex,
    }
    try:
        try:
            parsed_due = date.fromisoformat(payment_due_date.strip())
        except ValueError as exc:
            raise BusinessRuleViolationError(
                "Ngày đến hạn thanh toán không đúng định dạng YYYY-MM-DD."
            ) from exc

        try:
            parsed_version = int(version.strip())
        except ValueError as exc:
            raise BusinessRuleViolationError("Phiên bản hồ sơ không hợp lệ.") from exc

        req_payload = UpdatePaymentDueDateRequest(
            payment_due_date=parsed_due,
            reason=reason,
            version=parsed_version,
            idempotency_key=idempotency_key,
        )
        updated = service.update_payment_due_date(
            code_norm,
            req_payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except ValidationError as exc:
        return _render_detail_response(
            request,
            service=service,
            current_user=current_user,
            order_code=code_norm,
            http_status=status.HTTP_400_BAD_REQUEST,
            error_message=exc.errors()[0].get(
                "msg", "Dữ liệu cập nhật ngày đến hạn chưa hợp lệ."
            ),
            due_date_form_data=preserved,
        )
    except BusinessRuleViolationError as exc:
        return _render_detail_response(
            request,
            service=service,
            current_user=current_user,
            order_code=code_norm,
            http_status=status.HTTP_400_BAD_REQUEST,
            error_message=exc.message,
            due_date_form_data=preserved,
        )
    except ConflictError as exc:
        preserved["idempotency_key"] = uuid.uuid4().hex
        return _render_detail_response(
            request,
            service=service,
            current_user=current_user,
            order_code=code_norm,
            http_status=status.HTTP_409_CONFLICT,
            error_message=exc.message,
            due_date_form_data=preserved,
        )

    redirect_url = f"/finance/receivables/{code_norm}?due_date_updated=1"
    if updated.idempotent_replay:
        redirect_url += "&replay=1"
    return RedirectResponse(url=redirect_url, status_code=status.HTTP_303_SEE_OTHER)


@router.get("/finance/coordination/{order_code}", response_class=HTMLResponse)
def finance_coordination_view(
    request: Request,
    order_code: str,
    current_user: UserSession = Depends(require_role(_COORDINATION_ROLES)),
    service: ReceivableService = Depends(_get_receivable_service),
):
    try:
        item = service.get_coordination_info(
            order_code, actor_role=current_user.role
        )
    except EntityNotFoundError as exc:
        r404 = templates.TemplateResponse(
            request=request,
            name="error/404.html",
            context={"current_user": current_user, "error": exc.message},
            status_code=status.HTTP_404_NOT_FOUND,
        )
        apply_no_cache_headers(r404)
        return r404

    resp = templates.TemplateResponse(
        request=request,
        name="finance/receivables/coordination.html",
        context={
            "active_tab": "finance_receivables",
            "current_user": current_user,
            "coord": item,
        },
    )
    apply_no_cache_headers(resp)
    return resp
