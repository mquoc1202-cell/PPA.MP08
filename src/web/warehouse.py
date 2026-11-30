from datetime import datetime
from typing import Dict, List, Optional
import uuid

from fastapi import APIRouter, Depends, Form, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import BusinessRuleViolationError, ConflictError, EntityNotFoundError
from src.core.security import apply_no_cache_headers, require_role
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.warehouse import (
    WarehouseLotCompleteRequest,
    WarehouseLotCreateRequest,
    WarehouseLotLineInput,
    WarehouseLotLineUpdateRequest,
    WarehouseLotUpdateRequest,
)
from src.services.warehouse_service import WarehouseService

router = APIRouter(tags=["Warehouse Web SSR (WHS-01)"])
templates = Jinja2Templates(directory="src/templates")

_READ_ROLES = [
    UserRole.WHS.value,
    UserRole.SAL.value,
    UserRole.MGR.value,
]


def _get_warehouse_service(db: Session = Depends(get_db)) -> WarehouseService:
    return WarehouseService(db)


def _parse_optional_dt(raw: Optional[str]) -> Optional[datetime]:
    val = (raw or "").strip()
    if not val:
        return None
    return datetime.fromisoformat(val.replace(" ", "T"))


def _render_create_error(
    request: Request,
    *,
    service: WarehouseService,
    current_user: UserSession,
    msg: str,
    http_status: int,
    create_form_data: Dict[str, str],
) -> HTMLResponse:
    pending_orders, _ = service.repo.list_pending_warehouse_orders(page=1, page_size=20)
    lots, _ = service.repo.list_paginated_lots(page=1, page_size=15)
    orders_map = service.repo.get_orders_map_for_lots([lot.id for lot in lots])
    items = [service._to_summary(lot, orders_map.get(lot.id)) for lot in lots]
    resp = templates.TemplateResponse(
        request=request,
        name="warehouse/list.html",
        context={
            "active_tab": "warehouse_lots",
            "current_user": current_user,
            "pending_orders": pending_orders,
            "items": items,
            "total_items": len(items),
            "page": 1,
            "total_pages": 1,
            "filter_status": "",
            "filter_search": "",
            "create_form_data": create_form_data,
            "error_message": msg,
        },
        status_code=http_status,
    )
    apply_no_cache_headers(resp)
    return resp


@router.get("/warehouse-lots", response_class=HTMLResponse)
def warehouse_lots_list_view(
    request: Request,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseService = Depends(_get_warehouse_service),
):
    pending_orders, _ = service.repo.list_pending_warehouse_orders(search=search, page=1, page_size=20)
    lots, total = service.repo.list_paginated_lots(
        status=status_filter, search=search, page=page, page_size=15
    )
    orders_map = service.repo.get_orders_map_for_lots([lot.id for lot in lots])
    items = [service._to_summary(lot, orders_map.get(lot.id)) for lot in lots]
    total_pages = max(1, (total + 14) // 15)
    resp = templates.TemplateResponse(
        request=request,
        name="warehouse/list.html",
        context={
            "active_tab": "warehouse_lots",
            "current_user": current_user,
            "pending_orders": pending_orders,
            "items": items,
            "total_items": total,
            "page": page,
            "total_pages": total_pages,
            "filter_status": status_filter or "",
            "filter_search": search or "",
            "create_form_data": {"idempotency_key": uuid.uuid4().hex},
        },
    )
    apply_no_cache_headers(resp)
    return resp


@router.post("/warehouse-lots/create", response_class=HTMLResponse)
def warehouse_lots_create_submit(
    request: Request,
    order_code: str = Form(""),
    expected_inbound_time: Optional[str] = Form(default=""),
    expected_outbound_time: Optional[str] = Form(default=""),
    storage_requirements: Optional[str] = Form(default=""),
    handling_notes: Optional[str] = Form(default=""),
    item_code: str = Form(""),
    item_description: str = Form(""),
    counting_unit: str = Form(""),
    planned_quantity: str = Form(""),
    idempotency_key: Optional[str] = Form(default=None),
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseService = Depends(_get_warehouse_service),
):
    preserved: Dict[str, str] = {
        "order_code": order_code,
        "expected_inbound_time": expected_inbound_time or "",
        "expected_outbound_time": expected_outbound_time or "",
        "storage_requirements": storage_requirements or "",
        "handling_notes": handling_notes or "",
        "item_code": item_code,
        "item_description": item_description,
        "counting_unit": counting_unit,
        "planned_quantity": planned_quantity,
        "idempotency_key": idempotency_key or uuid.uuid4().hex,
    }
    try:
        try:
            qty = int(planned_quantity.strip())
        except ValueError as exc:
            raise BusinessRuleViolationError("Số lượng dự kiến phải là số nguyên dương (> 0).") from exc

        req_payload = WarehouseLotCreateRequest(
            order_code=order_code,
            expected_inbound_time=_parse_optional_dt(expected_inbound_time),
            expected_outbound_time=_parse_optional_dt(expected_outbound_time),
            storage_requirements=storage_requirements or None,
            handling_notes=handling_notes or None,
            lines=[
                WarehouseLotLineInput(
                    item_code=item_code,
                    item_description=item_description,
                    counting_unit=counting_unit,
                    planned_quantity=qty,
                )
            ],
            idempotency_key=idempotency_key,
        )
        detail = service.create_or_prepare_lot(
            req_payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except (ValueError, ValidationError) as exc:
        msg = (
            exc.errors()[0].get("msg", "Dữ liệu tạo hồ sơ lô chưa hợp lệ.")
            if isinstance(exc, ValidationError)
            else "Định dạng thời gian nhập/xuất dự kiến chưa hợp lệ."
        )
        return _render_create_error(
            request,
            service=service,
            current_user=current_user,
            msg=msg,
            http_status=status.HTTP_400_BAD_REQUEST,
            create_form_data=preserved,
        )
    except ConflictError as exc:
        return _render_create_error(
            request,
            service=service,
            current_user=current_user,
            msg=exc.message,
            http_status=status.HTTP_409_CONFLICT,
            create_form_data=preserved,
        )
    except EntityNotFoundError as exc:
        return _render_create_error(
            request,
            service=service,
            current_user=current_user,
            msg=exc.message,
            http_status=status.HTTP_404_NOT_FOUND,
            create_form_data=preserved,
        )
    except BusinessRuleViolationError as exc:
        return _render_create_error(
            request,
            service=service,
            current_user=current_user,
            msg=exc.message,
            http_status=status.HTTP_400_BAD_REQUEST,
            create_form_data=preserved,
        )

    redirect_url = f"/warehouse-lots/{detail.lot_code}?created=1"
    if detail.idempotent_replay:
        redirect_url += "&replay=1"
    return RedirectResponse(url=redirect_url, status_code=status.HTTP_303_SEE_OTHER)


@router.get("/warehouse-lots/{lot_code}", response_class=HTMLResponse)
def warehouse_lot_detail_view(
    request: Request,
    lot_code: str,
    created: Optional[str] = Query(default=None),
    replay: Optional[str] = Query(default=None),
    updated: Optional[str] = Query(default=None),
    line_added: Optional[str] = Query(default=None),
    line_updated: Optional[str] = Query(default=None),
    closed: Optional[str] = Query(default=None),
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseService = Depends(_get_warehouse_service),
):
    code_norm = lot_code.strip().upper()
    try:
        detail = service.get_lot_detail(code_norm, actor_role=current_user.role)
    except EntityNotFoundError as exc:
        resp = templates.TemplateResponse(
            request=request,
            name="error/404.html",
            context={"current_user": current_user, "error": exc.message},
            status_code=status.HTTP_404_NOT_FOUND,
        )
        apply_no_cache_headers(resp)
        return resp

    success_message = None
    if closed and replay:
        success_message = f"Lô kho {detail.lot_code} đã kết thúc dịch vụ trước đó — phản hồi idempotent an toàn (NFR-05)."
    elif closed:
        success_message = f"Đã kết thúc dịch vụ kho cho lô {detail.lot_code} (COMPLETED) và đồng bộ hoàn tất đơn liên kết."
    elif created and replay:
        success_message = f"Đơn {detail.order_code} đã có hồ sơ lô 1-1 {detail.lot_code} — hệ thống không tạo thêm lô trùng (NFR-05)."
    elif created:
        success_message = f"Đã chuẩn bị hồ sơ lô {detail.lot_code} cho đơn kho {detail.order_code} (tồn ban đầu = 0)."
    elif updated:
        success_message = f"Đã cập nhật thông tin yêu cầu bảo quản & kế hoạch lô {detail.lot_code}."
    elif line_added:
        success_message = f"Đã bổ sung dòng hàng mới (tồn = 0) vào hồ sơ lô {detail.lot_code}."
    elif line_updated:
        success_message = f"Đã cập nhật dòng hàng trên hồ sơ lô {detail.lot_code}."

    resp = templates.TemplateResponse(
        request=request,
        name="warehouse/detail.html",
        context={
            "active_tab": "warehouse_lots",
            "current_user": current_user,
            "detail": detail,
            "lot_form_data": {},
            "line_add_form_data": {},
            "line_edit_form_data": {},
            "success_message": success_message,
            "error_message": None,
        },
    )
    apply_no_cache_headers(resp)
    return resp


def _render_detail_error(
    request: Request,
    *,
    service: WarehouseService,
    current_user: UserSession,
    code_norm: str,
    msg: str,
    http_status: int,
    lot_form_data: Optional[Dict[str, str]] = None,
    line_add_form_data: Optional[Dict[str, str]] = None,
    line_edit_form_data: Optional[Dict[str, str]] = None,
) -> HTMLResponse:
    try:
        detail = service.get_lot_detail(code_norm, actor_role=current_user.role)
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
        name="warehouse/detail.html",
        context={
            "active_tab": "warehouse_lots",
            "current_user": current_user,
            "detail": detail,
            "lot_form_data": lot_form_data or {},
            "line_add_form_data": line_add_form_data or {},
            "line_edit_form_data": line_edit_form_data or {},
            "success_message": None,
            "error_message": msg,
        },
        status_code=http_status,
    )
    apply_no_cache_headers(resp)
    return resp


@router.post("/warehouse-lots/{lot_code}/update", response_class=HTMLResponse)
def warehouse_lot_update_submit(
    request: Request,
    lot_code: str,
    expected_inbound_time: Optional[str] = Form(default=""),
    expected_outbound_time: Optional[str] = Form(default=""),
    contact_name: Optional[str] = Form(default=""),
    contact_phone: Optional[str] = Form(default=""),
    storage_requirements: Optional[str] = Form(default=""),
    handling_notes: Optional[str] = Form(default=""),
    version: int = Form(...),
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseService = Depends(_get_warehouse_service),
):
    code_norm = lot_code.strip().upper()
    preserved: Dict[str, str] = {
        "expected_inbound_time": expected_inbound_time or "",
        "expected_outbound_time": expected_outbound_time or "",
        "contact_name": contact_name or "",
        "contact_phone": contact_phone or "",
        "storage_requirements": storage_requirements or "",
        "handling_notes": handling_notes or "",
    }
    try:
        req_payload = WarehouseLotUpdateRequest(
            expected_inbound_time=_parse_optional_dt(expected_inbound_time),
            expected_outbound_time=_parse_optional_dt(expected_outbound_time),
            contact_name=(contact_name or "").strip() or None,
            contact_phone=(contact_phone or "").strip() or None,
            storage_requirements=storage_requirements,
            handling_notes=handling_notes,
            version=version,
        )
        service.update_lot_details(
            code_norm,
            req_payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except (ValueError, ValidationError) as exc:
        msg = (
            exc.errors()[0].get("msg", "Dữ liệu cập nhật lô chưa hợp lệ.")
            if isinstance(exc, ValidationError)
            else "Định dạng thời gian dự kiến chưa hợp lệ."
        )
        return _render_detail_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=msg,
            http_status=status.HTTP_400_BAD_REQUEST,
            lot_form_data=preserved,
        )
    except ConflictError as exc:
        return _render_detail_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_409_CONFLICT,
            lot_form_data=preserved,
        )
    except EntityNotFoundError as exc:
        return _render_detail_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_404_NOT_FOUND,
            lot_form_data=preserved,
        )
    except BusinessRuleViolationError as exc:
        return _render_detail_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_400_BAD_REQUEST,
            lot_form_data=preserved,
        )

    return RedirectResponse(
        url=f"/warehouse-lots/{code_norm}?updated=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/warehouse-lots/{lot_code}/lines", response_class=HTMLResponse)
def warehouse_lot_add_line_submit(
    request: Request,
    lot_code: str,
    item_code: str = Form(""),
    item_description: str = Form(""),
    counting_unit: str = Form(""),
    planned_quantity: str = Form(""),
    version: Optional[int] = Form(default=None),
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseService = Depends(_get_warehouse_service),
):
    code_norm = lot_code.strip().upper()
    preserved: Dict[str, str] = {
        "item_code": item_code,
        "item_description": item_description,
        "counting_unit": counting_unit,
        "planned_quantity": planned_quantity,
    }
    try:
        try:
            qty = int(planned_quantity.strip())
        except ValueError as exc:
            raise BusinessRuleViolationError("Số lượng dự kiến phải là số nguyên dương (> 0).") from exc

        req_payload = WarehouseLotLineInput(
            item_code=item_code,
            item_description=item_description,
            counting_unit=counting_unit,
            planned_quantity=qty,
        )
        service.add_lot_line(
            code_norm,
            req_payload,
            version=version,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except ValidationError as exc:
        return _render_detail_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.errors()[0].get("msg", "Dữ liệu dòng hàng chưa hợp lệ."),
            http_status=status.HTTP_400_BAD_REQUEST,
            line_add_form_data=preserved,
        )
    except ConflictError as exc:
        return _render_detail_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_409_CONFLICT,
            line_add_form_data=preserved,
        )
    except EntityNotFoundError as exc:
        return _render_detail_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_404_NOT_FOUND,
            line_add_form_data=preserved,
        )
    except BusinessRuleViolationError as exc:
        return _render_detail_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_400_BAD_REQUEST,
            line_add_form_data=preserved,
        )

    return RedirectResponse(
        url=f"/warehouse-lots/{code_norm}?line_added=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/warehouse-lots/{lot_code}/lines/{line_id}/update", response_class=HTMLResponse)
def warehouse_lot_update_line_submit(
    request: Request,
    lot_code: str,
    line_id: int,
    item_code: Optional[str] = Form(default=None),
    item_description: Optional[str] = Form(default=None),
    counting_unit: Optional[str] = Form(default=None),
    planned_quantity: str = Form(""),
    version: int = Form(...),
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseService = Depends(_get_warehouse_service),
):
    code_norm = lot_code.strip().upper()
    preserved: Dict[str, str] = {
        "line_id": str(line_id),
        "item_code": item_code or "",
        "item_description": item_description or "",
        "counting_unit": counting_unit or "",
        "planned_quantity": planned_quantity,
    }
    try:
        qty: Optional[int] = None
        if planned_quantity.strip():
            try:
                qty = int(planned_quantity.strip())
            except ValueError as exc:
                raise BusinessRuleViolationError("Số lượng dự kiến phải là số nguyên dương (> 0).") from exc

        req_payload = WarehouseLotLineUpdateRequest(
            item_code=item_code,
            item_description=item_description,
            counting_unit=counting_unit,
            planned_quantity=qty,
            version=version,
        )
        service.update_lot_line(
            code_norm,
            line_id,
            req_payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except ValidationError as exc:
        return _render_detail_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.errors()[0].get("msg", "Dữ liệu cập nhật dòng hàng chưa hợp lệ."),
            http_status=status.HTTP_400_BAD_REQUEST,
            line_edit_form_data=preserved,
        )
    except ConflictError as exc:
        return _render_detail_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_409_CONFLICT,
            line_edit_form_data=preserved,
        )
    except EntityNotFoundError as exc:
        return _render_detail_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_404_NOT_FOUND,
            line_edit_form_data=preserved,
        )
    except BusinessRuleViolationError as exc:
        return _render_detail_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_400_BAD_REQUEST,
            line_edit_form_data=preserved,
        )

    return RedirectResponse(
        url=f"/warehouse-lots/{code_norm}?line_updated=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )


def _render_close_page(
    request: Request,
    *,
    service: WarehouseService,
    current_user: UserSession,
    code_norm: str,
    http_status: int = status.HTTP_200_OK,
    error_message: Optional[str] = None,
    form_data: Optional[Dict[str, str]] = None,
) -> HTMLResponse:
    try:
        detail = service.get_lot_detail(code_norm, actor_role=current_user.role)
        readiness = service.get_completion_readiness(
            code_norm, actor_role=current_user.role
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

    resolved_form = dict(form_data or {})
    if "idempotency_key" not in resolved_form or not resolved_form["idempotency_key"]:
        resolved_form["idempotency_key"] = uuid.uuid4().hex

    resp = templates.TemplateResponse(
        request=request,
        name="warehouse/lot_close.html",
        context={
            "active_tab": "warehouse_lots",
            "current_user": current_user,
            "lot": detail,
            "readiness": readiness,
            "form_data": resolved_form if form_data is not None else {"idempotency_key": resolved_form["idempotency_key"]},
            "error_message": error_message,
            "success_message": None,
        },
        status_code=http_status,
    )
    apply_no_cache_headers(resp)
    return resp


@router.get("/warehouse-lots/{lot_code}/close", response_class=HTMLResponse)
def warehouse_lot_close_view(
    request: Request,
    lot_code: str,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseService = Depends(_get_warehouse_service),
):
    code_norm = lot_code.strip().upper()
    return _render_close_page(
        request,
        service=service,
        current_user=current_user,
        code_norm=code_norm,
    )


@router.post("/warehouse-lots/{lot_code}/close", response_class=HTMLResponse)
def warehouse_lot_close_submit(
    request: Request,
    lot_code: str,
    version: int = Form(...),
    no_more_inbound_confirmed: Optional[str] = Form(default=None),
    completion_note: Optional[str] = Form(default=None),
    idempotency_key: Optional[str] = Form(default=None),
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseService = Depends(_get_warehouse_service),
):
    code_norm = lot_code.strip().upper()
    confirmed_bool = str(no_more_inbound_confirmed or "").strip().lower() in {
        "true",
        "on",
        "1",
        "yes",
    }
    preserved: Dict[str, str] = {
        "no_more_inbound_confirmed": "1" if confirmed_bool else "",
        "completion_note": completion_note or "",
        "idempotency_key": idempotency_key or uuid.uuid4().hex,
    }
    try:
        req_payload = WarehouseLotCompleteRequest(
            version=version,
            no_more_inbound_confirmed=confirmed_bool,
            completion_note=completion_note,
            idempotency_key=idempotency_key,
        )
        detail = service.complete_lot(
            code_norm,
            req_payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except ValidationError as exc:
        return _render_close_page(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            http_status=status.HTTP_400_BAD_REQUEST,
            error_message=exc.errors()[0].get("msg", "Dữ liệu xác nhận kết thúc chưa hợp lệ."),
            form_data=preserved,
        )
    except ConflictError as exc:
        return _render_close_page(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            http_status=status.HTTP_409_CONFLICT,
            error_message=exc.message,
            form_data=preserved,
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
    except BusinessRuleViolationError as exc:
        return _render_close_page(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            http_status=status.HTTP_400_BAD_REQUEST,
            error_message=exc.message,
            form_data=preserved,
        )

    redirect_url = f"/warehouse-lots/{detail.lot_code}?closed=1"
    if detail.idempotent_replay:
        redirect_url += "&replay=1"
    return RedirectResponse(url=redirect_url, status_code=status.HTTP_303_SEE_OTHER)
