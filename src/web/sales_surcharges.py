import math
from typing import Optional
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
from src.schemas.order_surcharge import SurchargeCreateRequest, SurchargeDecisionRequest
from src.services.customer_service import ConcurrencyConflictError
from src.services.service_order_service import ServiceOrderService
from src.services.surcharge_service import SurchargeService

router = APIRouter(tags=["Order Surcharges Web (SAL-08)"])
_READ_ROLES = [
    UserRole.MGR.value,
    UserRole.SAL.value,
    UserRole.FIN.value,
    UserRole.DSP.value,
    UserRole.WHS.value,
]
_PROPOSE_ROLES = [UserRole.SAL.value, UserRole.DSP.value, UserRole.WHS.value]


def _get_surcharge_service(db: Session = Depends(get_db)) -> SurchargeService:
    return SurchargeService(db)


@router.get("/sales/surcharges", response_class=HTMLResponse)
def sales_surcharges_list_view(
    request: Request,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    service_type: Optional[str] = Query(default=None),
    order_code: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    proposed: Optional[str] = Query(default=None),
    reviewed: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: SurchargeService = Depends(_get_surcharge_service),
):
    page_size = 15
    items, total = service.list_surcharges(
        status=status_filter,
        service_type=service_type,
        order_code=order_code,
        search=search,
        page=page,
        page_size=page_size,
        actor_role=current_user.role,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total else 1
    success_message = None
    if proposed:
        success_message = f"Đã gửi đề nghị phụ phí {proposed} ở trạng thái PENDING chờ Quản lý (MGR) duyệt."
    elif reviewed:
        success_message = f"Đã xử lý quyết định phê duyệt cho đề nghị phụ phí {reviewed} (BR-13 / BR-17)."

    resp = templates.TemplateResponse(
        request=request,
        name="sales/surcharges/list.html",
        context={
            "active_tab": "sales_surcharges",
            "current_user": current_user,
            "items": items,
            "total_items": total,
            "page": page,
            "total_pages": total_pages,
            "filter_status": status_filter or "",
            "filter_service_type": service_type or "",
            "filter_order_code": order_code or "",
            "filter_search": search or "",
            "surcharge_form_data": {"order_code": order_code or ""},
            "success_message": success_message,
            "error_message": None,
        },
    )
    apply_no_cache_headers(resp)
    return resp


@router.post("/sales/orders/{order_code}/surcharges", response_class=HTMLResponse)
async def sales_orders_create_surcharge_submit(
    request: Request,
    order_code: str,
    reason: str = Form(""),
    amount_vnd: str = Form(""),
    notes: Optional[str] = Form(default=None),
    evidence_file: Optional[UploadFile] = File(default=None),
    current_user: UserSession = Depends(require_role(_PROPOSE_ROLES)),
    service: SurchargeService = Depends(_get_surcharge_service),
    db: Session = Depends(get_db),
):
    code_norm = order_code.strip().upper()
    preserved = {
        "order_code": code_norm,
        "reason": reason,
        "amount_vnd": amount_vnd,
        "notes": notes or "",
    }
    file_name: Optional[str] = None
    file_bytes: Optional[bytes] = None
    if evidence_file is not None and (evidence_file.filename or "").strip():
        file_name = evidence_file.filename
        file_bytes = await evidence_file.read()

    def _render_err(msg: str, http_status: int):
        if current_user.role == UserRole.SAL.value:
            try:
                detail = ServiceOrderService(db).get_order_detail(code_norm, actor_role=current_user.role)
                resp = templates.TemplateResponse(
                    request=request,
                    name="sales/orders/detail.html",
                    context={
                        "active_tab": "sales_orders",
                        "current_user": current_user,
                        "detail": detail,
                        "contact_form_data": {},
                        "surcharge_form_data": preserved,
                        "success_message": None,
                        "error_message": msg,
                    },
                    status_code=http_status,
                )
                apply_no_cache_headers(resp)
                return resp
            except EntityNotFoundError:
                pass
        items, total = service.list_surcharges(order_code=code_norm, page=1, page_size=15, actor_role=current_user.role)
        resp = templates.TemplateResponse(
            request=request,
            name="sales/surcharges/list.html",
            context={
                "active_tab": "sales_surcharges",
                "current_user": current_user,
                "items": items,
                "total_items": total,
                "page": 1,
                "total_pages": max(1, math.ceil(total / 15)) if total else 1,
                "filter_status": "",
                "filter_service_type": "",
                "filter_order_code": code_norm,
                "filter_search": "",
                "surcharge_form_data": preserved,
                "success_message": None,
                "error_message": msg,
            },
            status_code=http_status,
        )
        apply_no_cache_headers(resp)
        return resp

    try:
        raw_amount = str(amount_vnd or "").replace(".", "").replace(",", "").strip()
        try:
            amt_int = int(raw_amount)
        except ValueError as exc:
            raise BusinessRuleViolationError("Số tiền phụ phí phải là số nguyên dương VND.") from exc

        validated = SurchargeCreateRequest(reason=reason, amount_vnd=amt_int, notes=notes)
        item = service.create_surcharge(
            code_norm,
            reason=validated.reason,
            amount_vnd=validated.amount_vnd,
            notes=validated.notes,
            evidence_filename=file_name,
            evidence_bytes=file_bytes,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except (BusinessRuleViolationError, EntityNotFoundError) as exc:
        return _render_err(exc.message, status.HTTP_400_BAD_REQUEST)
    except ValidationError as exc:
        first_err = exc.errors()[0].get("msg", "Dữ liệu đề nghị phụ phí chưa hợp lệ.")
        return _render_err(first_err, status.HTTP_400_BAD_REQUEST)

    if current_user.role == UserRole.SAL.value:
        return RedirectResponse(
            url=f"/sales/orders/{code_norm}?surcharge_created={item.surcharge_code}",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    return RedirectResponse(
        url=f"/sales/surcharges?order_code={code_norm}&proposed={item.surcharge_code}",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/sales/surcharges/{surcharge_code}/decision", response_class=HTMLResponse)
def sales_surcharges_decision_submit(
    request: Request,
    surcharge_code: str,
    decision: str = Form(...),
    review_notes: Optional[str] = Form(default=None),
    version: int = Form(...),
    redirect_order_code: Optional[str] = Form(default=None),
    current_user: UserSession = Depends(require_role([UserRole.MGR.value])),
    service: SurchargeService = Depends(_get_surcharge_service),
):
    code_norm = surcharge_code.strip().upper()

    def _render_err(msg: str, http_status: int):
        items, total = service.list_surcharges(page=1, page_size=15, actor_role=current_user.role)
        resp = templates.TemplateResponse(
            request=request,
            name="sales/surcharges/list.html",
            context={
                "active_tab": "sales_surcharges",
                "current_user": current_user,
                "items": items,
                "total_items": total,
                "page": 1,
                "total_pages": max(1, math.ceil(total / 15)) if total else 1,
                "filter_status": "",
                "filter_service_type": "",
                "filter_order_code": "",
                "filter_search": "",
                "surcharge_form_data": {},
                "success_message": None,
                "error_message": msg,
            },
            status_code=http_status,
        )
        apply_no_cache_headers(resp)
        return resp

    try:
        validated = SurchargeDecisionRequest(decision=decision, review_notes=review_notes, version=version)
        item = service.review_surcharge(
            code_norm,
            decision=validated.decision,
            review_notes=validated.review_notes,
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
        return _render_err(exc.errors()[0].get("msg", "Dữ liệu phê duyệt không hợp lệ."), status.HTTP_400_BAD_REQUEST)

    if redirect_order_code:
        return RedirectResponse(
            url=f"/sales/orders/{redirect_order_code.strip().upper()}?surcharge_reviewed={item.surcharge_code}",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    return RedirectResponse(
        url=f"/sales/surcharges?reviewed={item.surcharge_code}",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/sales/surcharges/{surcharge_code}/evidence")
def sales_surcharges_evidence_download(
    surcharge_code: str,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: SurchargeService = Depends(_get_surcharge_service),
):
    try:
        data, orig_name, mime_type = service.get_evidence_file(
            surcharge_code.strip().upper(),
            actor_role=current_user.role,
        )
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
