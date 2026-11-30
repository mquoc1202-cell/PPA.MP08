from datetime import date, timedelta
import math
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.core.security import apply_no_cache_headers, require_role
from src.core.templates import templates
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.service_order import (
    ConfirmQuoteOrderRequest,
    ServiceOrderContactNoteUpdateRequest,
)
from src.services.customer_service import ConcurrencyConflictError
from src.services.service_order_service import ServiceOrderService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
router = APIRouter(tags=["Sales Service Orders Web (SAL-06)"])


def _get_order_service(db: Session = Depends(get_db)) -> ServiceOrderService:
    return ServiceOrderService(db)


@router.get("/sales/orders", response_class=HTMLResponse)
def sales_orders_list_view(
    request: Request,
    service_type: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    payment_status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.MGR.value])),
    service: ServiceOrderService = Depends(_get_order_service),
):
    page_size = 15
    items, total = service.list_orders(
        service_type=service_type,
        status=status_filter,
        payment_status=payment_status,
        search=search,
        page=page,
        page_size=page_size,
        actor_role=current_user.role,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total else 1
    resp = templates.TemplateResponse(
        request=request,
        name="sales/orders/list.html",
        context={
            "active_tab": "sales_orders",
            "current_user": current_user,
            "items": items,
            "total_items": total,
            "page": page,
            "total_pages": total_pages,
            "filter_service_type": service_type or "",
            "filter_status": status_filter or "",
            "filter_payment_status": payment_status or "",
            "filter_search": search or "",
        },
    )
    apply_no_cache_headers(resp)
    return resp


@router.get("/sales/orders/{order_code}", response_class=HTMLResponse)
def sales_orders_detail_view(
    request: Request,
    order_code: str,
    created: Optional[str] = Query(default=None),
    note_updated: Optional[str] = Query(default=None),
    surcharge_created: Optional[str] = Query(default=None),
    surcharge_reviewed: Optional[str] = Query(default=None),
    cancel_proposed: Optional[str] = Query(default=None),
    cancelled: Optional[str] = Query(default=None),
    cancel_rejected: Optional[str] = Query(default=None),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.MGR.value])),
    service: ServiceOrderService = Depends(_get_order_service),
):
    try:
        detail = service.get_order_detail(order_code, actor_role=current_user.role)
    except EntityNotFoundError as exc:
        return templates.TemplateResponse(
            request=request,
            name="error/404.html",
            context={"current_user": current_user, "error": exc.message},
            status_code=status.HTTP_404_NOT_FOUND,
        )

    success_message = None
    if created == "replay":
        success_message = f"Yêu cầu này đã được xác nhận trước đó — hiển thị lại đơn {detail.order_code} (BR-05)."
    elif created:
        success_message = (
            f"Đã xác nhận báo giá {detail.locked_quote_code}, tạo đơn {detail.order_code} (CONFIRMED) "
            f"và khởi tạo bản ghi vận hành {detail.operational_record_code} ({detail.operational_status})."
        )
    elif note_updated:
        success_message = "Đã cập nhật ghi chú liên hệ chăm sóc khách hàng và lưu nhật ký kiểm toán BR-17."
    elif surcharge_created:
        success_message = f"Đã gửi đề nghị phụ phí {surcharge_created} (PENDING) chờ Quản lý (MGR) phê duyệt."
    elif surcharge_reviewed:
        success_message = f"Đã xử lý quyết định phụ phí {surcharge_reviewed} và đồng bộ tổng phải thu BR-13."
    elif cancel_proposed:
        success_message = f"Đã ghi nhận đề xuất hủy đơn {cancel_proposed} (PENDING_REVIEW) chờ Quản lý (MGR) xem xét."
    elif cancelled:
        success_message = f"Đã hủy đơn {detail.order_code} trước thực hiện, giải phóng tài nguyên & điều chỉnh công nợ về 0 VND (BR-13 / NFR-05)."
    elif cancel_rejected:
        success_message = f"Quản lý đã từ chối đề xuất hủy đơn {cancel_rejected}; đơn tiếp tục giữ trạng thái hiệu lực."

    resp = templates.TemplateResponse(
        request=request,
        name="sales/orders/detail.html",
        context={
            "active_tab": "sales_orders",
            "current_user": current_user,
            "detail": detail,
            "contact_form_data": {},
            "surcharge_form_data": {},
            "cancel_proposal_form_data": {},
            "cancel_confirm_form_data": {},
            "success_message": success_message,
            "error_message": None,
        },
    )
    apply_no_cache_headers(resp)
    return resp


@router.post("/sales/orders/{order_code}/contact-notes", response_class=HTMLResponse)
async def sales_orders_update_contact_notes(
    request: Request,
    order_code: str,
    contact_notes: str = Form(""),
    contact_channel: str = Form("PHONE"),
    entry_type: str = Form("CONTACT_NOTE"),
    actual_contact_at: Optional[str] = Form(default=None),
    reason: Optional[str] = Form(default=None),
    impact_summary: Optional[str] = Form(default=None),
    version: int = Form(...),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: ServiceOrderService = Depends(_get_order_service),
):
    code_norm = order_code.strip().upper()
    raw_form = dict(await request.form())
    preserved = {
        "contact_notes": contact_notes,
        "contact_channel": contact_channel,
        "entry_type": entry_type,
        "actual_contact_at": actual_contact_at or "",
        "reason": reason or "",
        "impact_summary": impact_summary or "",
    }

    def _render_err(msg: str, http_status: int):
        detail = service.get_order_detail(code_norm, actor_role=current_user.role)
        resp = templates.TemplateResponse(
            request=request,
            name="sales/orders/detail.html",
            context={
                "active_tab": "sales_orders",
                "current_user": current_user,
                "detail": detail,
                "contact_form_data": preserved,
                "success_message": None,
                "error_message": msg,
            },
            status_code=http_status,
        )
        apply_no_cache_headers(resp)
        return resp

    try:
        ServiceOrderService.assert_no_forbidden_update_fields(raw_form.keys())
        validated = ServiceOrderContactNoteUpdateRequest(
            contact_notes=contact_notes,
            contact_channel=contact_channel,
            entry_type=entry_type,
            actual_contact_at=actual_contact_at,
            reason=reason,
            impact_summary=impact_summary,
            version=version,
        )
        service.update_contact_notes(
            code_norm,
            contact_notes=validated.contact_notes,
            contact_channel=validated.contact_channel,
            entry_type=validated.entry_type,
            actual_contact_at=validated.actual_contact_at,
            reason=validated.reason,
            impact_summary=validated.impact_summary,
            version=validated.version,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except ConcurrencyConflictError as exc:
        return _render_err(exc.message, status.HTTP_409_CONFLICT)
    except (BusinessRuleViolationError, EntityNotFoundError) as exc:
        return _render_err(exc.message, status.HTTP_400_BAD_REQUEST)
    except ValidationError as exc:
        first_err = exc.errors()[0].get("msg", "Dữ liệu cập nhật ghi chú liên hệ chưa hợp lệ.")
        return _render_err(first_err, status.HTTP_400_BAD_REQUEST)

    return RedirectResponse(
        url=f"/sales/orders/{code_norm}?note_updated=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/sales/quotes/{quote_code}/confirm-order", response_class=HTMLResponse)
def sales_quote_confirm_order_form(
    request: Request,
    quote_code: str,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: ServiceOrderService = Depends(_get_order_service),
):
    code_norm = quote_code.strip().upper()
    try:
        ctx = service.get_confirmation_context(code_norm, actor_role=current_user.role)
    except EntityNotFoundError as exc:
        return templates.TemplateResponse(
            request=request,
            name="error/404.html",
            context={"current_user": current_user, "error": exc.message},
            status_code=status.HTTP_404_NOT_FOUND,
        )

    quote_detail = ctx["quote"]
    if quote_detail.order_code:
        return RedirectResponse(
            url=f"/sales/orders/{quote_detail.order_code}?created=replay",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    today_hcm = service.quote_service._now_hcm().date()
    default_due = (today_hcm + timedelta(days=7)).isoformat()
    req_entity = ctx["request_entity"]
    form_data = {
        "payment_due_date": default_due,
        "committed_schedule_summary": quote_detail.expected_schedule_summary,
        "contact_channel": "EMAIL",
        "actual_feedback_at": "",
        "feedback_content": "",
        "shipper_name": "",
        "shipper_phone": "",
        "consignee_name": req_entity.contact_name if quote_detail.service_type != "FREIGHT" else "",
        "consignee_phone": req_entity.phone_normalized if quote_detail.service_type != "FREIGHT" else "",
    }
    resp = templates.TemplateResponse(
        request=request,
        name="sales/orders/confirm.html",
        context={
            "active_tab": "sales_orders",
            "current_user": current_user,
            "quote": quote_detail,
            "effective_details": ctx["effective_details"],
            "lot_lines": ctx["lot_lines"],
            "form_data": form_data,
            "error_message": None,
        },
    )
    apply_no_cache_headers(resp)
    return resp


@router.post("/sales/quotes/{quote_code}/confirm-order", response_class=HTMLResponse)
async def sales_quote_confirm_order_submit(
    request: Request,
    quote_code: str,
    payment_due_date: str = Form(""),
    quote_version: int = Form(...),
    committed_schedule_summary: Optional[str] = Form(default=None),
    contact_channel: str = Form("EMAIL"),
    actual_feedback_at: Optional[str] = Form(default=None),
    feedback_content: Optional[str] = Form(default=None),
    shipper_name: Optional[str] = Form(default=None),
    shipper_phone: Optional[str] = Form(default=None),
    consignee_name: Optional[str] = Form(default=None),
    consignee_phone: Optional[str] = Form(default=None),
    evidence_file: Optional[UploadFile] = File(default=None),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: ServiceOrderService = Depends(_get_order_service),
):
    code_norm = quote_code.strip().upper()
    preserved = {
        "payment_due_date": payment_due_date,
        "committed_schedule_summary": committed_schedule_summary or "",
        "contact_channel": contact_channel,
        "actual_feedback_at": actual_feedback_at or "",
        "feedback_content": feedback_content or "",
        "shipper_name": shipper_name or "",
        "shipper_phone": shipper_phone or "",
        "consignee_name": consignee_name or "",
        "consignee_phone": consignee_phone or "",
    }
    file_name: Optional[str] = None
    file_bytes: Optional[bytes] = None
    if evidence_file is not None and (evidence_file.filename or "").strip():
        file_name = evidence_file.filename
        file_bytes = await evidence_file.read()

    def _render_error(msg: str, http_status: int):
        ctx = service.get_confirmation_context(code_norm, actor_role=current_user.role)
        resp = templates.TemplateResponse(
            request=request,
            name="sales/orders/confirm.html",
            context={
                "active_tab": "sales_orders",
                "current_user": current_user,
                "quote": ctx["quote"],
                "effective_details": ctx["effective_details"],
                "lot_lines": ctx["lot_lines"],
                "form_data": preserved,
                "error_message": msg,
            },
            status_code=http_status,
        )
        apply_no_cache_headers(resp)
        return resp

    try:
        try:
            due_dt = date.fromisoformat((payment_due_date or "").strip())
        except ValueError as exc:
            raise BusinessRuleViolationError(
                "Vui lòng nhập ngày đến hạn thanh toán đúng định dạng YYYY-MM-DD."
            ) from exc

        validated = ConfirmQuoteOrderRequest(
            payment_due_date=due_dt,
            quote_version=quote_version,
            committed_schedule_summary=committed_schedule_summary,
            contact_channel=contact_channel,
            actual_feedback_at=actual_feedback_at,
            feedback_content=feedback_content,
            shipper_name=shipper_name,
            shipper_phone=shipper_phone,
            consignee_name=consignee_name,
            consignee_phone=consignee_phone,
        )
        detail = service.confirm_quote_and_create_order(
            code_norm,
            payment_due_date=validated.payment_due_date,
            quote_version=validated.quote_version,
            committed_schedule_summary=validated.committed_schedule_summary,
            contact_channel=validated.contact_channel,
            actual_feedback_at=validated.actual_feedback_at,
            feedback_content=validated.feedback_content,
            evidence_filename=file_name,
            evidence_bytes=file_bytes,
            shipper_name=validated.shipper_name,
            shipper_phone=validated.shipper_phone,
            consignee_name=validated.consignee_name,
            consignee_phone=validated.consignee_phone,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except ConcurrencyConflictError as exc:
        return _render_error(exc.message, status.HTTP_409_CONFLICT)
    except (BusinessRuleViolationError, EntityNotFoundError) as exc:
        return _render_error(exc.message, status.HTTP_400_BAD_REQUEST)
    except ValidationError as exc:
        first_err = exc.errors()[0].get("msg", "Dữ liệu xác nhận đơn chưa hợp lệ.")
        return _render_error(first_err, status.HTTP_400_BAD_REQUEST)

    flag = "replay" if detail.idempotent_replay else "1"
    return RedirectResponse(
        url=f"/sales/orders/{detail.order_code}?created={flag}",
        status_code=status.HTTP_303_SEE_OTHER,
    )
