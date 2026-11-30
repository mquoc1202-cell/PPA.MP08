from datetime import date, timedelta
import math
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.core.security import apply_no_cache_headers, require_role
from src.core.templates import templates
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.quote import QuoteLineInput
from src.services.customer_service import ConcurrencyConflictError
from src.services.quote_service import QuoteService
from src.services.sales_intake_service import ServiceRequestIntakeService

HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
router = APIRouter(prefix="/sales/quotes", tags=["Sales Quotations Web (SAL-04)"])


def _get_quote_service(db: Session = Depends(get_db)) -> QuoteService:
    return QuoteService(db)


def _get_intake_service(db: Session = Depends(get_db)) -> ServiceRequestIntakeService:
    return ServiceRequestIntakeService(db)


def _default_lines() -> List[Dict[str, Any]]:
    return [{"description": "", "unit": "Chuyến", "quantity": "1", "unit_price_vnd": "0", "notes": ""}]


def _extract_quote_lines(form) -> List[Dict[str, Any]]:
    descs = form.getlist("line_desc")
    units = form.getlist("line_unit")
    qtys = form.getlist("line_qty")
    prices = form.getlist("line_price")
    notes_list = form.getlist("line_notes")
    max_len = max(len(descs), len(units), len(qtys), len(prices), len(notes_list))
    lines: List[Dict[str, Any]] = []
    for i in range(max_len):
        d = str(descs[i]).strip() if i < len(descs) else ""
        u = str(units[i]).strip() if i < len(units) else "Chuyến"
        q = str(qtys[i]).strip() if i < len(qtys) else "1"
        p = str(prices[i]).strip() if i < len(prices) else "0"
        n = str(notes_list[i]).strip() if i < len(notes_list) else ""
        if d or q or p:
            lines.append(
                {
                    "description": d,
                    "unit": u,
                    "quantity": q,
                    "unit_price_vnd": p,
                    "notes": n,
                }
            )
    return lines


def _build_line_inputs(raw_lines: List[Dict[str, Any]]) -> List[QuoteLineInput]:
    validated: List[QuoteLineInput] = []
    for item in raw_lines:
        raw_price = str(item.get("unit_price_vnd") or "").replace(".", "").replace(",", "").strip()
        try:
            price_int = int(raw_price)
        except ValueError as exc:
            raise BusinessRuleViolationError("Đơn giá VND của dòng phí phải là số nguyên không âm.") from exc
        validated.append(
            QuoteLineInput(
                description=str(item.get("description") or ""),
                unit=str(item.get("unit") or ""),
                quantity=item.get("quantity"),
                unit_price_vnd=price_int,
                notes=str(item.get("notes") or "") or None,
            )
        )
    return validated


@router.get("", response_class=HTMLResponse)
def sales_quotes_list_view(
    request: Request,
    request_code: Optional[str] = Query(default=None),
    service_type: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.MGR.value])),
    service: QuoteService = Depends(_get_quote_service),
):
    page_size = 15
    items, total = service.list_quotes(
        request_code=request_code,
        service_type=service_type,
        status=status_filter,
        search=search,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total else 1
    resp = templates.TemplateResponse(
        request=request,
        name="sales/quotes/list.html",
        context={
            "active_tab": "sales_quotes",
            "current_user": current_user,
            "items": items,
            "total_items": total,
            "page": page,
            "total_pages": total_pages,
            "filter_request_code": request_code or "",
            "filter_service_type": service_type or "",
            "filter_status": status_filter or "",
            "filter_search": search or "",
        },
    )
    apply_no_cache_headers(resp)
    return resp


@router.get("/create", response_class=HTMLResponse)
def sales_quotes_create_form(
    request: Request,
    request_code: Optional[str] = Query(default=None),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    intake_service: ServiceRequestIntakeService = Depends(_get_intake_service),
):
    eligible_clarifying, _ = intake_service.list_inbox(status="CLARIFYING", page=1, page_size=100)
    eligible_quoting, _ = intake_service.list_inbox(status="QUOTING", page=1, page_size=100)
    eligible_requests = [r for r in (eligible_clarifying + eligible_quoting) if r.attached_customer_code]

    default_valid = (date.today() + timedelta(days=7)).isoformat()
    resp = templates.TemplateResponse(
        request=request,
        name="sales/quotes/form.html",
        context={
            "active_tab": "sales_quotes",
            "current_user": current_user,
            "is_edit": False,
            "quote_code": None,
            "eligible_requests": eligible_requests,
            "form_data": {
                "request_code": (request_code or "").strip().upper(),
                "valid_until": default_valid,
            },
            "lines": _default_lines(),
            "error_message": None,
        },
    )
    apply_no_cache_headers(resp)
    return resp


@router.post("/create", response_class=HTMLResponse)
async def sales_quotes_create_submit(
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: QuoteService = Depends(_get_quote_service),
    intake_service: ServiceRequestIntakeService = Depends(_get_intake_service),
):
    form = await request.form()
    raw_lines = _extract_quote_lines(form)
    form_data = {key: str(val) for key, val in form.items()}

    def _render_error(msg: str, code: int = status.HTTP_400_BAD_REQUEST) -> HTMLResponse:
        eligible_c, _ = intake_service.list_inbox(status="CLARIFYING", page=1, page_size=100)
        eligible_q, _ = intake_service.list_inbox(status="QUOTING", page=1, page_size=100)
        eligible_requests = [r for r in (eligible_c + eligible_q) if r.attached_customer_code]
        resp = templates.TemplateResponse(
            request=request,
            name="sales/quotes/form.html",
            context={
                "active_tab": "sales_quotes",
                "current_user": current_user,
                "is_edit": False,
                "quote_code": None,
                "eligible_requests": eligible_requests,
                "form_data": form_data,
                "lines": raw_lines if raw_lines else _default_lines(),
                "error_message": msg,
            },
            status_code=code,
        )
        apply_no_cache_headers(resp)
        return resp

    try:
        valid_date = date.fromisoformat(str(form_data.get("valid_until") or "").strip())
    except ValueError:
        return _render_error("Ngày hết hiệu lực không đúng định dạng YYYY-MM-DD.")

    try:
        line_inputs = _build_line_inputs(raw_lines)
        created = service.create_draft_quote(
            request_code=str(form_data.get("request_code") or ""),
            scope_summary=str(form_data.get("scope_summary") or ""),
            expected_schedule_summary=str(form_data.get("expected_schedule_summary") or ""),
            valid_until=valid_date,
            conditions=str(form_data.get("conditions") or ""),
            internal_notes=str(form_data.get("internal_notes") or "") or None,
            lines=line_inputs,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
        )
    except ValidationError as exc:
        return _render_error(exc.errors()[0].get("msg", "Dữ liệu dòng phí không hợp lệ."))
    except (BusinessRuleViolationError, EntityNotFoundError) as exc:
        return _render_error(exc.message)

    return RedirectResponse(
        url=f"/sales/quotes/{created.quote_code}?created=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/{quote_code}/edit", response_class=HTMLResponse)
def sales_quotes_edit_form(
    request: Request,
    quote_code: str,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: QuoteService = Depends(_get_quote_service),
):
    code_norm = quote_code.strip().upper()
    try:
        detail = service.get_quote_detail(code_norm)
    except EntityNotFoundError as exc:
        return templates.TemplateResponse(
            request=request,
            name="error/404.html",
            context={"current_user": current_user, "error": exc.message},
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if detail.status != "DRAFT":
        return RedirectResponse(url=f"/sales/quotes/{code_norm}", status_code=status.HTTP_303_SEE_OTHER)

    resp = templates.TemplateResponse(
        request=request,
        name="sales/quotes/form.html",
        context={
            "active_tab": "sales_quotes",
            "current_user": current_user,
            "is_edit": True,
            "quote_code": detail.quote_code,
            "detail": detail,
            "eligible_requests": [],
            "form_data": {
                "version": str(detail.version),
                "request_code": detail.request_code,
                "scope_summary": detail.scope_summary,
                "expected_schedule_summary": detail.expected_schedule_summary,
                "valid_until": detail.valid_until_iso,
                "conditions": detail.conditions,
                "internal_notes": detail.internal_notes or "",
            },
            "lines": [
                {
                    "description": l.description,
                    "unit": l.unit,
                    "quantity": l.quantity,
                    "unit_price_vnd": str(l.unit_price_vnd),
                    "notes": l.notes or "",
                }
                for l in detail.lines
            ],
            "error_message": None,
        },
    )
    apply_no_cache_headers(resp)
    return resp


@router.post("/{quote_code}/edit", response_class=HTMLResponse)
async def sales_quotes_edit_submit(
    request: Request,
    quote_code: str,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: QuoteService = Depends(_get_quote_service),
):
    code_norm = quote_code.strip().upper()
    form = await request.form()
    raw_lines = _extract_quote_lines(form)
    form_data = {key: str(val) for key, val in form.items()}
    detail = service.get_quote_detail(code_norm)

    def _render_error(msg: str, code: int = status.HTTP_400_BAD_REQUEST) -> HTMLResponse:
        resp = templates.TemplateResponse(
            request=request,
            name="sales/quotes/form.html",
            context={
                "active_tab": "sales_quotes",
                "current_user": current_user,
                "is_edit": True,
                "quote_code": detail.quote_code,
                "detail": detail,
                "eligible_requests": [],
                "form_data": form_data,
                "lines": raw_lines if raw_lines else _default_lines(),
                "error_message": msg,
            },
            status_code=code,
        )
        apply_no_cache_headers(resp)
        return resp

    try:
        valid_date = date.fromisoformat(str(form_data.get("valid_until") or "").strip())
        ver = int(str(form_data.get("version") or "0"))
    except ValueError:
        return _render_error("Phiên bản hoặc ngày hết hiệu lực không hợp lệ.")

    try:
        line_inputs = _build_line_inputs(raw_lines)
        service.update_draft_quote(
            code_norm,
            version=ver,
            scope_summary=str(form_data.get("scope_summary") or ""),
            expected_schedule_summary=str(form_data.get("expected_schedule_summary") or ""),
            valid_until=valid_date,
            conditions=str(form_data.get("conditions") or ""),
            internal_notes=str(form_data.get("internal_notes") or "") or None,
            lines=line_inputs,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
        )
    except ConcurrencyConflictError as exc:
        return _render_error(exc.message, code=status.HTTP_409_CONFLICT)
    except ValidationError as exc:
        return _render_error(exc.errors()[0].get("msg", "Dữ liệu dòng phí không hợp lệ."))
    except BusinessRuleViolationError as exc:
        return _render_error(exc.message)

    return RedirectResponse(url=f"/sales/quotes/{code_norm}?updated=1", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{quote_code}/issue", response_class=HTMLResponse)
def sales_quotes_issue_submit(
    request: Request,
    quote_code: str,
    version: int = Form(...),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: QuoteService = Depends(_get_quote_service),
):
    code_norm = quote_code.strip().upper()
    try:
        service.issue_quote(
            code_norm,
            version=version,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
        )
    except ConcurrencyConflictError as exc:
        detail = service.get_quote_detail(code_norm)
        resp = templates.TemplateResponse(
            request=request,
            name="sales/quotes/detail.html",
            context={
                "active_tab": "sales_quotes",
                "current_user": current_user,
                "detail": detail,
                "feedback_form_data": {},
                "success_message": None,
                "error_message": exc.message,
            },
            status_code=status.HTTP_409_CONFLICT,
        )
        apply_no_cache_headers(resp)
        return resp
    except (BusinessRuleViolationError, EntityNotFoundError) as exc:
        detail = service.get_quote_detail(code_norm)
        resp = templates.TemplateResponse(
            request=request,
            name="sales/quotes/detail.html",
            context={
                "active_tab": "sales_quotes",
                "current_user": current_user,
                "detail": detail,
                "feedback_form_data": {},
                "success_message": None,
                "error_message": exc.message,
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
        apply_no_cache_headers(resp)
        return resp

    return RedirectResponse(url=f"/sales/quotes/{code_norm}?issued=1", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/{quote_code}/pdf")
def sales_quotes_pdf_download(
    quote_code: str,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.MGR.value])),
    service: QuoteService = Depends(_get_quote_service),
):
    try:
        pdf_bytes, filename = service.render_quote_pdf_bytes(quote_code.strip().upper())
    except EntityNotFoundError as exc:
        return Response(content=exc.message, status_code=status.HTTP_404_NOT_FOUND)
    resp = Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
    apply_no_cache_headers(resp)
    return resp


@router.post("/{quote_code}/revise", response_class=HTMLResponse)
def sales_quotes_revise_submit(
    request: Request,
    quote_code: str,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: QuoteService = Depends(_get_quote_service),
):
    code_norm = quote_code.strip().upper()
    try:
        revised = service.revise_quote(
            code_norm,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
        )
    except (BusinessRuleViolationError, EntityNotFoundError) as exc:
        detail = service.get_quote_detail(code_norm)
        resp = templates.TemplateResponse(
            request=request,
            name="sales/quotes/detail.html",
            context={
                "active_tab": "sales_quotes",
                "current_user": current_user,
                "detail": detail,
                "feedback_form_data": {},
                "success_message": None,
                "error_message": exc.message,
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
        apply_no_cache_headers(resp)
        return resp
    return RedirectResponse(url=f"/sales/quotes/{revised.quote_code}/edit", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{quote_code}/feedback", response_class=HTMLResponse)
async def sales_quotes_feedback_submit(
    request: Request,
    quote_code: str,
    outcome: str = Form(...),
    contact_channel: str = Form("PHONE"),
    version: int = Form(...),
    actual_feedback_at: Optional[str] = Form(default=None),
    feedback_content: Optional[str] = Form(default=None),
    evidence_file: Optional[UploadFile] = File(default=None),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: QuoteService = Depends(_get_quote_service),
):
    code_norm = quote_code.strip().upper()
    preserved = {
        "outcome": outcome,
        "contact_channel": contact_channel,
        "actual_feedback_at": actual_feedback_at or "",
        "feedback_content": feedback_content or "",
    }
    file_name: Optional[str] = None
    file_bytes: Optional[bytes] = None
    if evidence_file is not None and (evidence_file.filename or "").strip():
        file_name = evidence_file.filename
        file_bytes = await evidence_file.read()

    try:
        service.record_feedback(
            code_norm,
            outcome=outcome,
            contact_channel=contact_channel,
            actual_feedback_at=actual_feedback_at,
            feedback_content=feedback_content,
            version=version,
            evidence_filename=file_name,
            evidence_bytes=file_bytes,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
        )
    except ConcurrencyConflictError as exc:
        detail = service.get_quote_detail(code_norm)
        resp = templates.TemplateResponse(
            request=request,
            name="sales/quotes/detail.html",
            context={
                "active_tab": "sales_quotes",
                "current_user": current_user,
                "detail": detail,
                "feedback_form_data": preserved,
                "success_message": None,
                "error_message": exc.message,
            },
            status_code=status.HTTP_409_CONFLICT,
        )
        apply_no_cache_headers(resp)
        return resp
    except (BusinessRuleViolationError, EntityNotFoundError) as exc:
        detail = service.get_quote_detail(code_norm)
        resp = templates.TemplateResponse(
            request=request,
            name="sales/quotes/detail.html",
            context={
                "active_tab": "sales_quotes",
                "current_user": current_user,
                "detail": detail,
                "feedback_form_data": preserved,
                "success_message": None,
                "error_message": exc.message,
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
        apply_no_cache_headers(resp)
        return resp

    return RedirectResponse(url=f"/sales/quotes/{code_norm}?feedback_saved=1", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/{quote_code}/feedback/evidence")
def sales_quotes_feedback_evidence_download(
    quote_code: str,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.MGR.value])),
    service: QuoteService = Depends(_get_quote_service),
):
    try:
        data, orig_name, mime_type = service.get_feedback_evidence_file(quote_code.strip().upper())
    except EntityNotFoundError as exc:
        return Response(content=exc.message, status_code=status.HTTP_404_NOT_FOUND)
    resp = Response(
        content=data,
        media_type=mime_type,
        headers={
            "Content-Disposition": f'attachment; filename="{orig_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
    apply_no_cache_headers(resp)
    return resp


@router.get("/{quote_code}", response_class=HTMLResponse)
def sales_quotes_detail_view(
    request: Request,
    quote_code: str,
    created: Optional[str] = Query(default=None),
    updated: Optional[str] = Query(default=None),
    issued: Optional[str] = Query(default=None),
    feedback_saved: Optional[str] = Query(default=None),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.MGR.value])),
    service: QuoteService = Depends(_get_quote_service),
):
    code_norm = quote_code.strip().upper()
    try:
        detail = service.get_quote_detail(code_norm)
    except EntityNotFoundError as exc:
        return templates.TemplateResponse(
            request=request,
            name="error/404.html",
            context={"current_user": current_user, "error": exc.message},
            status_code=status.HTTP_404_NOT_FOUND,
        )

    success_message = None
    if created:
        success_message = "Đã tạo bản nháp báo giá (DRAFT) theo chuẩn BR-03."
    elif updated:
        success_message = "Đã cập nhật bản nháp báo giá và tính lại tổng VND."
    elif issued:
        success_message = "Đã phát hành báo giá (SENT), thay thế các bản cũ (nếu có) và cập nhật yêu cầu sang QUOTING."
    elif feedback_saved:
        success_message = "Đã ghi nhận phản hồi khách hàng và cập nhật trạng thái báo giá (BR-04)."

    resp = templates.TemplateResponse(
        request=request,
        name="sales/quotes/detail.html",
        context={
            "active_tab": "sales_quotes",
            "current_user": current_user,
            "detail": detail,
            "feedback_form_data": {},
            "success_message": success_message,
            "error_message": None,
        },
    )
    apply_no_cache_headers(resp)
    return resp
