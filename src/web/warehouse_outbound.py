from datetime import datetime
from typing import Any, Dict, List, Optional
import uuid
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import BusinessRuleViolationError, ConflictError, EntityNotFoundError
from src.core.security import apply_no_cache_headers, require_role
from src.models.user import UserRole
from src.models.warehouse_outbound import OutboundReceiptStatus
from src.schemas.auth import UserSession
from src.schemas.warehouse_outbound import (
    OutboundReceiptCancelRequest,
    OutboundReceiptConfirmRequest,
    OutboundReceiptDraftRequest,
    OutboundReceiptLineInput,
)
from src.services.warehouse_outbound_service import WarehouseOutboundService
from src.services.warehouse_service import WarehouseService

router = APIRouter(tags=["Warehouse Outbound Web SSR (WHS-03)"])
templates = Jinja2Templates(directory="src/templates")
HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

_READ_ROLES = [
    UserRole.WHS.value,
    UserRole.SAL.value,
    UserRole.MGR.value,
]


def _get_outbound_service(db: Session = Depends(get_db)) -> WarehouseOutboundService:
    return WarehouseOutboundService(db)


def _get_warehouse_service(db: Session = Depends(get_db)) -> WarehouseService:
    return WarehouseService(db)


def _extract_error_msg(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        msgs = [e.get("msg", "Dữ liệu không hợp lệ.") for e in exc.errors()]
        return "; ".join(msgs)
    return str(exc)


def _build_draft_payload_from_form(
    form: Any, lot_lines: List[Any]
) -> tuple[OutboundReceiptDraftRequest, Dict[str, str]]:
    raw_map: Dict[str, str] = {k: v for k, v in form.items() if isinstance(v, str)}

    raw_issued_at = (raw_map.get("issued_at") or "").strip()
    if not raw_issued_at:
        raise ValueError("Thời điểm xuất kho là bắt buộc theo mẫu TPL-WHS-001.")
    try:
        parsed_dt = datetime.fromisoformat(raw_issued_at.replace(" ", "T"))
    except ValueError as exc:
        raise ValueError("Định dạng thời điểm xuất kho không hợp lệ.") from exc

    line_inputs: List[OutboundReceiptLineInput] = []
    for ln in lot_lines:
        raw_qty = (raw_map.get(f"qty_{ln.id}") or "").strip()
        if not raw_qty:
            continue
        try:
            qty_val = int(raw_qty)
        except ValueError as exc:
            raise ValueError(
                f"Số lượng xuất cho dòng '{ln.item_code}' phải là số nguyên dương."
            ) from exc
        if qty_val <= 0:
            raise ValueError(
                f"Số lượng xuất cho dòng '{ln.item_code}' phải lớn hơn 0."
            )
        line_inputs.append(
            OutboundReceiptLineInput(
                warehouse_lot_line_id=ln.id,
                issued_quantity=qty_val,
                line_notes=raw_map.get(f"line_notes_{ln.id}") or None,
            )
        )

    if not line_inputs:
        raise ValueError(
            "Vui lòng nhập số lượng xuất (> 0) cho ít nhất một dòng hàng thuộc lô."
        )

    req = OutboundReceiptDraftRequest(
        issued_at=parsed_dt,
        recipient_name=raw_map.get("recipient_name") or "",
        destination_unit=raw_map.get("destination_unit") or "",
        linked_transport_order_code=raw_map.get("linked_transport_order_code") or None,
        notes=raw_map.get("notes") or None,
        version=int(raw_map["version"]) if raw_map.get("version") else None,
        lines=line_inputs,
    )
    return req, raw_map


@router.get("/warehouse-lots/{lot_code}/outbound-receipts/new", response_class=HTMLResponse)
def new_outbound_receipt_page(
    lot_code: str,
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseOutboundService = Depends(_get_outbound_service),
    lot_service: WarehouseService = Depends(_get_warehouse_service),
):
    lot_detail = lot_service.get_lot_detail(lot_code, actor_role=current_user.role)
    if not lot_detail.can_create_outbound:
        raise BusinessRuleViolationError(
            lot_detail.edit_block_reason
            or "Lô hàng hoặc đơn hàng liên kết hiện không ở trạng thái cho phép lập phiếu xuất."
        )
    transport_candidates = service.list_transport_candidates(
        lot_detail.lot_code, actor_role=current_user.role
    )
    default_now = datetime.now(HCM_TZ).strftime("%Y-%m-%dT%H:%M")
    resp = templates.TemplateResponse(
        request=request,
        name="warehouse/outbound_form.html",
        context={
            "active_tab": "warehouse_lots",
            "current_user": current_user,
            "lot": lot_detail,
            "receipt": None,
            "transport_candidates": transport_candidates,
            "form_data": {"issued_at": default_now},
            "error_message": None,
            "is_edit": False,
        },
    )
    apply_no_cache_headers(resp)
    return resp


@router.post("/warehouse-lots/{lot_code}/outbound-receipts", response_class=HTMLResponse)
async def create_outbound_receipt_submit(
    lot_code: str,
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseOutboundService = Depends(_get_outbound_service),
    lot_service: WarehouseService = Depends(_get_warehouse_service),
):
    lot_detail = lot_service.get_lot_detail(lot_code, actor_role=current_user.role)
    form = await request.form()
    raw_map: Dict[str, str] = {k: v for k, v in form.items() if isinstance(v, str)}

    try:
        payload, raw_map = _build_draft_payload_from_form(form, lot_detail.lines)
        created = service.create_draft_receipt(
            lot_code,
            payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
        return RedirectResponse(
            url=f"/warehouse-lots/{lot_detail.lot_code}/outbound-receipts/{created.receipt_code}?created=1",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except (ValueError, ValidationError, BusinessRuleViolationError, ConflictError) as exc:
        transport_candidates = service.list_transport_candidates(
            lot_detail.lot_code, actor_role=current_user.role
        )
        http_code = (
            status.HTTP_409_CONFLICT
            if isinstance(exc, ConflictError)
            else status.HTTP_400_BAD_REQUEST
        )
        resp = templates.TemplateResponse(
            request=request,
            name="warehouse/outbound_form.html",
            context={
                "active_tab": "warehouse_lots",
                "current_user": current_user,
                "lot": lot_detail,
                "receipt": None,
                "transport_candidates": transport_candidates,
                "form_data": raw_map,
                "error_message": _extract_error_msg(exc),
                "is_edit": False,
            },
            status_code=http_code,
        )
        apply_no_cache_headers(resp)
        return resp


@router.get(
    "/warehouse-lots/{lot_code}/outbound-receipts/{receipt_code}",
    response_class=HTMLResponse,
)
def outbound_receipt_detail_page(
    lot_code: str,
    receipt_code: str,
    request: Request,
    created: Optional[str] = None,
    updated: Optional[str] = None,
    posted: Optional[str] = None,
    already_posted: Optional[str] = None,
    cancelled: Optional[str] = None,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseOutboundService = Depends(_get_outbound_service),
    lot_service: WarehouseService = Depends(_get_warehouse_service),
):
    receipt = service.get_receipt_detail(receipt_code, actor_role=current_user.role)
    if receipt.lot_code != lot_code.strip().upper():
        raise EntityNotFoundError(
            f"Phiếu xuất '{receipt.receipt_code}' không thuộc lô '{lot_code.strip().upper()}'."
        )
    lot_detail = lot_service.get_lot_detail(receipt.lot_code, actor_role=current_user.role)

    success_message = None
    warning_message = None
    if created == "1":
        success_message = (
            f"Đã lập phiếu xuất nháp {receipt.receipt_code} (DRAFT). Phiếu nháp chưa trừ tồn và không giữ trước số lượng."
        )
    elif updated == "1":
        success_message = f"Đã cập nhật phiếu xuất nháp {receipt.receipt_code}."
    elif posted == "1":
        success_message = (
            f"Đã xác nhận phiếu xuất {receipt.receipt_code} (POSTED) và trừ tồn kho thành công."
        )
    elif already_posted == "1":
        warning_message = (
            f"Phiếu xuất {receipt.receipt_code} đã được xác nhận POSTED trước đó; tồn kho không trừ thêm (NFR-05)."
        )
    elif cancelled == "1":
        success_message = f"Đã hủy phiếu xuất nháp {receipt.receipt_code} (CANCELLED)."

    resp = templates.TemplateResponse(
        request=request,
        name="warehouse/outbound_detail.html",
        context={
            "active_tab": "warehouse_lots",
            "current_user": current_user,
            "lot": lot_detail,
            "receipt": receipt,
            "success_message": success_message,
            "warning_message": warning_message,
            "error_message": None,
            "confirm_idempotency_key": str(uuid.uuid4()),
        },
    )
    apply_no_cache_headers(resp)
    return resp


@router.post(
    "/warehouse-lots/{lot_code}/outbound-receipts/{receipt_code}/confirm",
    response_class=HTMLResponse,
)
async def confirm_outbound_receipt_submit(
    lot_code: str,
    receipt_code: str,
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseOutboundService = Depends(_get_outbound_service),
    lot_service: WarehouseService = Depends(_get_warehouse_service),
):
    form = await request.form()
    try:
        version_val = int(form.get("version") or "1")
    except ValueError:
        version_val = 1
    idem_key = (form.get("idempotency_key") or "").strip() or None

    try:
        res = service.confirm_receipt(
            receipt_code,
            OutboundReceiptConfirmRequest(
                version=version_val, idempotency_key=idem_key
            ),
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
        flag = "already_posted=1" if res.idempotent_replay else "posted=1"
        return RedirectResponse(
            url=f"/warehouse-lots/{res.lot_code}/outbound-receipts/{res.receipt_code}?{flag}",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except (BusinessRuleViolationError, ConflictError) as exc:
        receipt = service.get_receipt_detail(receipt_code, actor_role=current_user.role)
        lot_detail = lot_service.get_lot_detail(receipt.lot_code, actor_role=current_user.role)
        http_code = (
            status.HTTP_409_CONFLICT
            if isinstance(exc, ConflictError)
            else status.HTTP_400_BAD_REQUEST
        )
        resp = templates.TemplateResponse(
            request=request,
            name="warehouse/outbound_detail.html",
            context={
                "active_tab": "warehouse_lots",
                "current_user": current_user,
                "lot": lot_detail,
                "receipt": receipt,
                "success_message": None,
                "warning_message": None,
                "error_message": str(exc),
                "confirm_idempotency_key": str(uuid.uuid4()),
            },
            status_code=http_code,
        )
        apply_no_cache_headers(resp)
        return resp


@router.get(
    "/warehouse-lots/{lot_code}/outbound-receipts/{receipt_code}/edit",
    response_class=HTMLResponse,
)
def edit_outbound_receipt_page(
    lot_code: str,
    receipt_code: str,
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseOutboundService = Depends(_get_outbound_service),
    lot_service: WarehouseService = Depends(_get_warehouse_service),
):
    receipt = service.get_receipt_detail(receipt_code, actor_role=current_user.role)
    if receipt.lot_code != lot_code.strip().upper():
        raise EntityNotFoundError(
            f"Phiếu xuất '{receipt.receipt_code}' không thuộc lô '{lot_code.strip().upper()}'."
        )
    if receipt.status == OutboundReceiptStatus.POSTED.value:
        raise BusinessRuleViolationError(
            f"Phiếu xuất '{receipt.receipt_code}' đã xác nhận POSTED, không thể sửa; vui lòng điều chỉnh theo WHS-05."
        )
    if receipt.status != OutboundReceiptStatus.DRAFT.value:
        raise BusinessRuleViolationError(
            f"Chỉ phiếu xuất DRAFT mới được chỉnh sửa (hiện tại: {receipt.status})."
        )
    lot_detail = lot_service.get_lot_detail(receipt.lot_code, actor_role=current_user.role)
    transport_candidates = service.list_transport_candidates(
        lot_detail.lot_code, actor_role=current_user.role
    )
    resp = templates.TemplateResponse(
        request=request,
        name="warehouse/outbound_form.html",
        context={
            "active_tab": "warehouse_lots",
            "current_user": current_user,
            "lot": lot_detail,
            "receipt": receipt,
            "transport_candidates": transport_candidates,
            "form_data": {},
            "error_message": None,
            "is_edit": True,
        },
    )
    apply_no_cache_headers(resp)
    return resp


@router.post(
    "/warehouse-lots/{lot_code}/outbound-receipts/{receipt_code}/update",
    response_class=HTMLResponse,
)
async def update_outbound_receipt_submit(
    lot_code: str,
    receipt_code: str,
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseOutboundService = Depends(_get_outbound_service),
    lot_service: WarehouseService = Depends(_get_warehouse_service),
):
    receipt = service.get_receipt_detail(receipt_code, actor_role=current_user.role)
    lot_detail = lot_service.get_lot_detail(receipt.lot_code, actor_role=current_user.role)
    form = await request.form()
    raw_map: Dict[str, str] = {k: v for k, v in form.items() if isinstance(v, str)}

    try:
        payload, raw_map = _build_draft_payload_from_form(form, lot_detail.lines)
        updated = service.update_draft_receipt(
            receipt_code,
            payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
        return RedirectResponse(
            url=f"/warehouse-lots/{updated.lot_code}/outbound-receipts/{updated.receipt_code}?updated=1",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except (ValueError, ValidationError, BusinessRuleViolationError, ConflictError) as exc:
        transport_candidates = service.list_transport_candidates(
            lot_detail.lot_code, actor_role=current_user.role
        )
        http_code = (
            status.HTTP_409_CONFLICT
            if isinstance(exc, ConflictError)
            else status.HTTP_400_BAD_REQUEST
        )
        resp = templates.TemplateResponse(
            request=request,
            name="warehouse/outbound_form.html",
            context={
                "active_tab": "warehouse_lots",
                "current_user": current_user,
                "lot": lot_detail,
                "receipt": receipt,
                "transport_candidates": transport_candidates,
                "form_data": raw_map,
                "error_message": _extract_error_msg(exc),
                "is_edit": True,
            },
            status_code=http_code,
        )
        apply_no_cache_headers(resp)
        return resp


@router.post(
    "/warehouse-lots/{lot_code}/outbound-receipts/{receipt_code}/cancel",
    response_class=HTMLResponse,
)
async def cancel_outbound_receipt_submit(
    lot_code: str,
    receipt_code: str,
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseOutboundService = Depends(_get_outbound_service),
    lot_service: WarehouseService = Depends(_get_warehouse_service),
):
    form = await request.form()
    try:
        version_val = int(form.get("version") or "1")
    except ValueError:
        version_val = 1
    reason_raw = (form.get("cancel_reason") or "").strip() or None

    try:
        cancelled = service.cancel_draft_receipt(
            receipt_code,
            OutboundReceiptCancelRequest(
                version=version_val, cancel_reason=reason_raw
            ),
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
        return RedirectResponse(
            url=f"/warehouse-lots/{cancelled.lot_code}/outbound-receipts/{cancelled.receipt_code}?cancelled=1",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except (ValidationError, BusinessRuleViolationError, ConflictError) as exc:
        receipt = service.get_receipt_detail(receipt_code, actor_role=current_user.role)
        lot_detail = lot_service.get_lot_detail(receipt.lot_code, actor_role=current_user.role)
        http_code = (
            status.HTTP_409_CONFLICT
            if isinstance(exc, ConflictError)
            else status.HTTP_400_BAD_REQUEST
        )
        resp = templates.TemplateResponse(
            request=request,
            name="warehouse/outbound_detail.html",
            context={
                "active_tab": "warehouse_lots",
                "current_user": current_user,
                "lot": lot_detail,
                "receipt": receipt,
                "success_message": None,
                "warning_message": None,
                "error_message": _extract_error_msg(exc),
                "confirm_idempotency_key": str(uuid.uuid4()),
            },
            status_code=http_code,
        )
        apply_no_cache_headers(resp)
        return resp
