from datetime import datetime
from typing import Any, Dict, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Request, UploadFile, status
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import (
    BusinessRuleViolationError,
    ConflictError,
    EntityNotFoundError,
)
from src.core.security import apply_no_cache_headers, require_role
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.warehouse_adjustment import (
    AdjustmentApproveRequest,
    AdjustmentCreateRequest,
    AdjustmentQueueFilter,
    AdjustmentRejectRequest,
)
from src.services.warehouse_adjustment_service import WarehouseAdjustmentService
from src.services.warehouse_service import WarehouseService

router = APIRouter(tags=["Warehouse Adjustment Web SSR (WHS-05)"])
templates = Jinja2Templates(directory="src/templates")
HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

_READ_ROLES = [
    UserRole.WHS.value,
    UserRole.SAL.value,
    UserRole.MGR.value,
]


def _get_adjustment_service(
    db: Session = Depends(get_db),
) -> WarehouseAdjustmentService:
    return WarehouseAdjustmentService(db)


def _get_warehouse_service(db: Session = Depends(get_db)) -> WarehouseService:
    return WarehouseService(db)


def _extract_error_msg(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return "; ".join(e.get("msg", "Dữ liệu không hợp lệ.") for e in exc.errors())
    return str(exc)


@router.get("/warehouse-adjustments", response_class=HTMLResponse)
def warehouse_adjustments_list_page(
    request: Request,
    lot_code: Optional[str] = None,
    status_param: Optional[str] = None,
    adjustment_type: Optional[str] = None,
    page: int = 1,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseAdjustmentService = Depends(_get_adjustment_service),
):
    raw_status = request.query_params.get("status", status_param)
    raw_filters: Dict[str, str] = {
        "lot_code": (lot_code or "").strip(),
        "status": (raw_status or "").strip(),
        "adjustment_type": (adjustment_type or "").strip(),
    }
    error_message: Optional[str] = None
    items = []
    total = 0
    total_pages = 1
    http_status = status.HTTP_200_OK

    try:
        filter_obj = AdjustmentQueueFilter(
            lot_code=raw_filters["lot_code"] or None,
            status=raw_filters["status"] or None,
            adjustment_type=raw_filters["adjustment_type"] or None,
            page=max(1, page),
            page_size=15,
        )
        items, total = service.list_adjustments(filter_obj, actor_role=current_user.role)
        total_pages = service.total_pages(total, filter_obj.page_size)
    except (ValidationError, BusinessRuleViolationError, ValueError) as exc:
        error_message = _extract_error_msg(exc)
        http_status = status.HTTP_400_BAD_REQUEST

    resp = templates.TemplateResponse(
        request,
        "warehouse/adjustments_list.html",
        {
            "current_user": current_user,
            "active_tab": "warehouse_adjustments",
            "items": items,
            "total": total,
            "page": max(1, page),
            "total_pages": total_pages,
            "filters": raw_filters,
            "error_message": error_message,
        },
        status_code=http_status,
    )
    apply_no_cache_headers(resp)
    return resp


@router.get("/warehouse-lots/{lot_code}/adjustments/new", response_class=HTMLResponse)
def warehouse_adjustment_create_form_page(
    request: Request,
    lot_code: str,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    adj_service: WarehouseAdjustmentService = Depends(_get_adjustment_service),
    whs_service: WarehouseService = Depends(_get_warehouse_service),
):
    try:
        lot_detail = whs_service.get_lot_detail(lot_code, actor_role=current_user.role)
    except EntityNotFoundError as exc:
        resp = templates.TemplateResponse(
            request,
            "error/404.html",
            {"current_user": current_user, "error": str(exc)},
            status_code=status.HTTP_404_NOT_FOUND,
        )
        apply_no_cache_headers(resp)
        return resp

    sources = []
    error_message: Optional[str] = None
    http_status = status.HTTP_200_OK
    try:
        sources = adj_service.list_adjustable_sources(lot_code, actor_role=current_user.role)
    except BusinessRuleViolationError as exc:
        error_message = str(exc)
        http_status = status.HTTP_400_BAD_REQUEST

    now_local = datetime.now(HCM_TZ).strftime("%Y-%m-%dT%H:%M")
    resp = templates.TemplateResponse(
        request,
        "warehouse/adjustment_form.html",
        {
            "current_user": current_user,
            "active_tab": "warehouse_adjustments",
            "lot": lot_detail,
            "sources": sources,
            "form_data": {"requested_at": now_local},
            "error_message": error_message,
        },
        status_code=http_status,
    )
    apply_no_cache_headers(resp)
    return resp


@router.post("/warehouse-lots/{lot_code}/adjustments", response_class=HTMLResponse)
async def warehouse_adjustment_create_submit(
    request: Request,
    lot_code: str,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    adj_service: WarehouseAdjustmentService = Depends(_get_adjustment_service),
    whs_service: WarehouseService = Depends(_get_warehouse_service),
):
    form = await request.form()
    raw_map: Dict[str, str] = {
        k: v for k, v in form.items() if isinstance(v, str)
    }

    evidence_tuple = None
    upload_obj = form.get("evidence_file")
    if isinstance(upload_obj, UploadFile) or (
        upload_obj is not None and hasattr(upload_obj, "filename") and hasattr(upload_obj, "read")
    ):
        if getattr(upload_obj, "filename", None):
            ev_bytes = await upload_obj.read()
            evidence_tuple = (upload_obj.filename, ev_bytes)

    try:
        lot_detail = whs_service.get_lot_detail(lot_code, actor_role=current_user.role)
    except EntityNotFoundError as exc:
        resp = templates.TemplateResponse(
            request,
            "error/404.html",
            {"current_user": current_user, "error": str(exc)},
            status_code=status.HTTP_404_NOT_FOUND,
        )
        apply_no_cache_headers(resp)
        return resp

    try:
        source_key = (raw_map.get("source_key") or "").strip()
        if ":" in source_key:
            parts = source_key.split(":", 2)
            if len(parts) != 3:
                raise ValueError("Vui lòng chọn dòng chứng từ nguồn hợp lệ.")
            adj_type, src_code, src_line_raw = parts
        else:
            adj_type = (raw_map.get("adjustment_type") or "").strip().upper()
            src_code = (raw_map.get("source_receipt_code") or "").strip().upper()
            src_line_raw = (raw_map.get("source_line_id") or "").strip()

        raw_dt = (raw_map.get("requested_at") or "").strip()
        if not raw_dt:
            raise ValueError("Thời điểm đề nghị là bắt buộc.")
        parsed_dt = datetime.fromisoformat(raw_dt.replace(" ", "T"))

        raw_qty = (raw_map.get("adjustment_quantity") or "").strip()
        try:
            qty_val = int(raw_qty)
            src_line_id = int(src_line_raw)
        except ValueError as exc:
            raise ValueError("Số lượng điều chỉnh và dòng nguồn phải là số nguyên dương.") from exc

        payload = AdjustmentCreateRequest(
            adjustment_type=adj_type,  # type: ignore[arg-type]
            source_receipt_code=src_code,
            source_line_id=src_line_id,
            adjustment_quantity=qty_val,
            requested_at=parsed_dt,
            reason=raw_map.get("reason") or "",
        )
        created = adj_service.create_adjustment_proposal(
            lot_code,
            payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            evidence_file=evidence_tuple,
        )
        return RedirectResponse(
            url=f"/warehouse-adjustments/{created.adjustment_code}?success=true",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except (ValidationError, BusinessRuleViolationError, ConflictError, ValueError) as exc:
        try:
            sources = adj_service.list_adjustable_sources(lot_code, actor_role=current_user.role)
        except BusinessRuleViolationError:
            sources = []
        resp = templates.TemplateResponse(
            request,
            "warehouse/adjustment_form.html",
            {
                "current_user": current_user,
                "active_tab": "warehouse_adjustments",
                "lot": lot_detail,
                "sources": sources,
                "form_data": raw_map,
                "error_message": _extract_error_msg(exc),
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
        apply_no_cache_headers(resp)
        return resp


@router.get("/warehouse-adjustments/{adjustment_code}", response_class=HTMLResponse)
def warehouse_adjustment_detail_page(
    request: Request,
    adjustment_code: str,
    success: Optional[str] = None,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseAdjustmentService = Depends(_get_adjustment_service),
):
    try:
        detail = service.get_adjustment_detail(adjustment_code, actor_role=current_user.role)
    except EntityNotFoundError as exc:
        resp = templates.TemplateResponse(
            request,
            "error/404.html",
            {"current_user": current_user, "error": str(exc)},
            status_code=status.HTTP_404_NOT_FOUND,
        )
        apply_no_cache_headers(resp)
        return resp

    success_message = (
        "Thao tác chứng từ điều chỉnh kho đã được ghi nhận thành công."
        if success == "true"
        else None
    )
    resp = templates.TemplateResponse(
        request,
        "warehouse/adjustment_detail.html",
        {
            "current_user": current_user,
            "active_tab": "warehouse_adjustments",
            "adj": detail,
            "success_message": success_message,
            "error_message": None,
            "decision_note_value": "",
        },
    )
    apply_no_cache_headers(resp)
    return resp


@router.get("/warehouse-adjustments/{adjustment_code}/evidence")
def warehouse_adjustment_evidence_download(
    adjustment_code: str,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseAdjustmentService = Depends(_get_adjustment_service),
):
    full_path, orig_name, mime_type = service.get_evidence_file(
        adjustment_code, actor_role=current_user.role
    )
    return FileResponse(
        path=full_path,
        media_type=mime_type,
        filename=orig_name,
        content_disposition_type="inline",
    )


@router.post("/warehouse-adjustments/{adjustment_code}/approve", response_class=HTMLResponse)
async def warehouse_adjustment_approve_submit(
    request: Request,
    adjustment_code: str,
    current_user: UserSession = Depends(require_role([UserRole.MGR.value])),
    service: WarehouseAdjustmentService = Depends(_get_adjustment_service),
):
    form = await request.form()
    raw_ver = str(form.get("version") or "0")
    raw_note = str(form.get("decision_note") or "")
    try:
        detail = service.approve_adjustment(
            adjustment_code,
            AdjustmentApproveRequest(
                version=int(raw_ver),
                decision_note=raw_note or None,
            ),
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
        return RedirectResponse(
            url=f"/warehouse-adjustments/{detail.adjustment_code}?success=true",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except EntityNotFoundError as exc:
        resp = templates.TemplateResponse(
            request,
            "error/404.html",
            {"current_user": current_user, "error": str(exc)},
            status_code=status.HTTP_404_NOT_FOUND,
        )
        apply_no_cache_headers(resp)
        return resp
    except (ValidationError, BusinessRuleViolationError, ConflictError, ValueError) as exc:
        detail = service.get_adjustment_detail(adjustment_code, actor_role=current_user.role)
        resp = templates.TemplateResponse(
            request,
            "warehouse/adjustment_detail.html",
            {
                "current_user": current_user,
                "active_tab": "warehouse_adjustments",
                "adj": detail,
                "success_message": None,
                "error_message": _extract_error_msg(exc),
                "decision_note_value": raw_note,
            },
            status_code=status.HTTP_409_CONFLICT if isinstance(exc, ConflictError) else status.HTTP_400_BAD_REQUEST,
        )
        apply_no_cache_headers(resp)
        return resp


@router.post("/warehouse-adjustments/{adjustment_code}/reject", response_class=HTMLResponse)
async def warehouse_adjustment_reject_submit(
    request: Request,
    adjustment_code: str,
    current_user: UserSession = Depends(require_role([UserRole.MGR.value])),
    service: WarehouseAdjustmentService = Depends(_get_adjustment_service),
):
    form = await request.form()
    raw_ver = str(form.get("version") or "0")
    raw_note = str(form.get("decision_note") or "")
    try:
        detail = service.reject_adjustment(
            adjustment_code,
            AdjustmentRejectRequest(
                version=int(raw_ver),
                decision_note=raw_note,
            ),
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
        return RedirectResponse(
            url=f"/warehouse-adjustments/{detail.adjustment_code}?success=true",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except EntityNotFoundError as exc:
        resp = templates.TemplateResponse(
            request,
            "error/404.html",
            {"current_user": current_user, "error": str(exc)},
            status_code=status.HTTP_404_NOT_FOUND,
        )
        apply_no_cache_headers(resp)
        return resp
    except (ValidationError, BusinessRuleViolationError, ConflictError, ValueError) as exc:
        detail = service.get_adjustment_detail(adjustment_code, actor_role=current_user.role)
        resp = templates.TemplateResponse(
            request,
            "warehouse/adjustment_detail.html",
            {
                "current_user": current_user,
                "active_tab": "warehouse_adjustments",
                "adj": detail,
                "success_message": None,
                "error_message": _extract_error_msg(exc),
                "decision_note_value": raw_note,
            },
            status_code=status.HTTP_409_CONFLICT if isinstance(exc, ConflictError) else status.HTTP_400_BAD_REQUEST,
        )
        apply_no_cache_headers(resp)
        return resp
