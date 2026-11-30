from datetime import datetime
from typing import Any, Dict, List, Optional
import uuid
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile

from src.core.database import get_db
from src.core.exceptions import BusinessRuleViolationError, ConflictError, EntityNotFoundError
from src.core.security import PermissionDeniedError, apply_no_cache_headers, require_role
from src.models.user import UserRole
from src.models.warehouse_inbound import InboundReceiptStatus
from src.schemas.auth import UserSession
from src.schemas.warehouse_inbound import (
    InboundReceiptCancelRequest,
    InboundReceiptConfirmRequest,
    InboundReceiptDraftRequest,
    InboundReceiptLineInput,
)
from src.services.warehouse_inbound_service import WarehouseInboundService
from src.services.warehouse_service import WarehouseService

router = APIRouter(tags=["Warehouse Inbound Web SSR (WHS-02)"])
templates = Jinja2Templates(directory="src/templates")
HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

_READ_ROLES = [
    UserRole.WHS.value,
    UserRole.SAL.value,
    UserRole.MGR.value,
]


def _get_inbound_service(db: Session = Depends(get_db)) -> WarehouseInboundService:
    return WarehouseInboundService(db)


def _get_warehouse_service(db: Session = Depends(get_db)) -> WarehouseService:
    return WarehouseService(db)


def _extract_error_msg(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        msgs = [e.get("msg", "Dữ liệu không hợp lệ.") for e in exc.errors()]
        return "; ".join(msgs)
    return str(exc)


def _build_draft_payload_from_form(
    form: Any, lot_lines: List[Any]
) -> tuple[InboundReceiptDraftRequest, Dict[str, str]]:
    raw_map: Dict[str, str] = {}
    for k, v in form.items():
        if isinstance(v, str):
            raw_map[k] = v

    raw_received_at = (raw_map.get("received_at") or "").strip()
    if not raw_received_at:
        raise ValueError("Thời điểm nhận hàng là bắt buộc theo mẫu TPL-WHS-001.")
    try:
        parsed_dt = datetime.fromisoformat(raw_received_at.replace(" ", "T"))
    except ValueError as exc:
        raise ValueError("Định dạng thời điểm nhận hàng không hợp lệ.") from exc

    line_inputs: List[InboundReceiptLineInput] = []
    for ln in lot_lines:
        qty_key = f"qty_{ln.id}"
        raw_qty = (raw_map.get(qty_key) or "").strip()
        if not raw_qty:
            continue
        try:
            qty_val = int(raw_qty)
        except ValueError as exc:
            raise ValueError(
                f"Số lượng thực nhận cho dòng '{ln.item_code}' phải là số nguyên dương."
            ) from exc
        if qty_val <= 0:
            raise ValueError(
                f"Số lượng thực nhận cho dòng '{ln.item_code}' phải lớn hơn 0."
            )
        line_inputs.append(
            InboundReceiptLineInput(
                warehouse_lot_line_id=ln.id,
                received_quantity=qty_val,
                line_condition=raw_map.get(f"line_condition_{ln.id}") or None,
                line_notes=raw_map.get(f"line_notes_{ln.id}") or None,
            )
        )

    if not line_inputs:
        raise ValueError(
            "Vui lòng nhập số lượng thực nhận (> 0) cho ít nhất một dòng hàng thuộc lô."
        )

    has_disc = raw_map.get("has_discrepancy") in ("1", "true", "on", "yes")
    req = InboundReceiptDraftRequest(
        received_at=parsed_dt,
        handover_person=raw_map.get("handover_person") or "",
        cargo_condition=raw_map.get("cargo_condition") or "",
        has_discrepancy=has_disc,
        discrepancy_reason=raw_map.get("discrepancy_reason") or None,
        notes=raw_map.get("notes") or None,
        version=int(raw_map["version"]) if raw_map.get("version") else None,
        lines=line_inputs,
    )
    return req, raw_map


@router.get("/warehouse-lots/{lot_code}/receipts/new", response_class=HTMLResponse)
def new_inbound_receipt_page(
    lot_code: str,
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    lot_service: WarehouseService = Depends(_get_warehouse_service),
):
    lot_detail = lot_service.get_lot_detail(lot_code, actor_role=current_user.role)
    if not lot_detail.can_create_receipt:
        raise BusinessRuleViolationError(
            lot_detail.edit_block_reason
            or "Lô hàng hoặc đơn hàng liên kết hiện không ở trạng thái cho phép lập phiếu nhập."
        )
    default_now = datetime.now(HCM_TZ).strftime("%Y-%m-%dT%H:%M")
    resp = templates.TemplateResponse(
        request=request,
        name="warehouse/receipt_form.html",
        context={
            "active_tab": "warehouse_lots",
            "current_user": current_user,
            "lot": lot_detail,
            "receipt": None,
            "form_data": {"received_at": default_now},
            "error_message": None,
            "is_edit": False,
        },
    )
    apply_no_cache_headers(resp)
    return resp


async def _extract_evidence_upload(
    form: Any,
) -> Optional[tuple[Optional[str], Optional[bytes]]]:
    uploaded = form.get("evidence_file")
    if isinstance(uploaded, UploadFile) and uploaded.filename and uploaded.filename.strip():
        raw_bytes = await uploaded.read()
        return uploaded.filename, raw_bytes
    return None


@router.post("/warehouse-lots/{lot_code}/receipts", response_class=HTMLResponse)
async def create_inbound_receipt_submit(
    lot_code: str,
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseInboundService = Depends(_get_inbound_service),
    lot_service: WarehouseService = Depends(_get_warehouse_service),
):
    lot_detail = lot_service.get_lot_detail(lot_code, actor_role=current_user.role)
    form = await request.form()
    raw_map: Dict[str, str] = {
        k: v for k, v in form.items() if isinstance(v, str)
    }

    try:
        payload, raw_map = _build_draft_payload_from_form(form, lot_detail.lines)
        evidence_pair = await _extract_evidence_upload(form)
        created = service.create_draft_receipt(
            lot_code,
            payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            evidence_file=evidence_pair,
        )
        return RedirectResponse(
            url=f"/warehouse-lots/{lot_detail.lot_code}/receipts/{created.receipt_code}?created=1",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except (ValueError, ValidationError, BusinessRuleViolationError, ConflictError) as exc:
        err_msg = _extract_error_msg(exc)
        http_code = (
            status.HTTP_409_CONFLICT
            if isinstance(exc, ConflictError)
            else status.HTTP_400_BAD_REQUEST
        )
        resp = templates.TemplateResponse(
            request=request,
            name="warehouse/receipt_form.html",
            context={
                "active_tab": "warehouse_lots",
                "current_user": current_user,
                "lot": lot_detail,
                "receipt": None,
                "form_data": raw_map,
                "error_message": err_msg,
                "is_edit": False,
            },
            status_code=http_code,
        )
        apply_no_cache_headers(resp)
        return resp


@router.get(
    "/warehouse-lots/{lot_code}/receipts/{receipt_code}",
    response_class=HTMLResponse,
)
def inbound_receipt_detail_page(
    lot_code: str,
    receipt_code: str,
    request: Request,
    created: Optional[str] = None,
    updated: Optional[str] = None,
    posted: Optional[str] = None,
    already_posted: Optional[str] = None,
    cancelled: Optional[str] = None,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseInboundService = Depends(_get_inbound_service),
    lot_service: WarehouseService = Depends(_get_warehouse_service),
):
    receipt = service.get_receipt_detail(receipt_code, actor_role=current_user.role)
    if receipt.lot_code != lot_code.strip().upper():
        raise EntityNotFoundError(
            f"Phiếu nhập '{receipt.receipt_code}' không thuộc lô '{lot_code.strip().upper()}'."
        )
    lot_detail = lot_service.get_lot_detail(receipt.lot_code, actor_role=current_user.role)

    success_message = None
    warning_message = None
    if created == "1":
        success_message = (
            f"Đã lập phiếu nhập nháp {receipt.receipt_code} (DRAFT). Tồn kho chỉ tăng khi xác nhận POSTED."
        )
    elif updated == "1":
        success_message = f"Đã cập nhật phiếu nhập nháp {receipt.receipt_code}."
    elif posted == "1":
        success_message = (
            f"Đã xác nhận phiếu {receipt.receipt_code} (POSTED) và hạch toán tồn kho thành công."
        )
    elif already_posted == "1":
        warning_message = (
            f"Phiếu nhập {receipt.receipt_code} đã được xác nhận POSTED trước đó; tồn kho không tăng thêm (NFR-05)."
        )
    elif cancelled == "1":
        success_message = f"Đã hủy phiếu nhập nháp {receipt.receipt_code} (CANCELLED)."

    resp = templates.TemplateResponse(
        request=request,
        name="warehouse/receipt_detail.html",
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
    "/warehouse-lots/{lot_code}/receipts/{receipt_code}/confirm",
    response_class=HTMLResponse,
)
async def confirm_inbound_receipt_submit(
    lot_code: str,
    receipt_code: str,
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseInboundService = Depends(_get_inbound_service),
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
            InboundReceiptConfirmRequest(
                version=version_val, idempotency_key=idem_key
            ),
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
        flag = "already_posted=1" if res.idempotent_replay else "posted=1"
        return RedirectResponse(
            url=f"/warehouse-lots/{res.lot_code}/receipts/{res.receipt_code}?{flag}",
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
            name="warehouse/receipt_detail.html",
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
    "/warehouse-lots/{lot_code}/receipts/{receipt_code}/edit",
    response_class=HTMLResponse,
)
def edit_inbound_receipt_page(
    lot_code: str,
    receipt_code: str,
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseInboundService = Depends(_get_inbound_service),
    lot_service: WarehouseService = Depends(_get_warehouse_service),
):
    receipt = service.get_receipt_detail(receipt_code, actor_role=current_user.role)
    if receipt.lot_code != lot_code.strip().upper():
        raise EntityNotFoundError(
            f"Phiếu nhập '{receipt.receipt_code}' không thuộc lô '{lot_code.strip().upper()}'."
        )
    if receipt.status == InboundReceiptStatus.POSTED.value:
        raise BusinessRuleViolationError(
            f"Phiếu nhập '{receipt.receipt_code}' đã xác nhận POSTED, không thể sửa; vui lòng điều chỉnh theo WHS-05."
        )
    if receipt.status != InboundReceiptStatus.DRAFT.value:
        raise BusinessRuleViolationError(
            f"Chỉ phiếu nhập DRAFT mới được chỉnh sửa (hiện tại: {receipt.status})."
        )
    lot_detail = lot_service.get_lot_detail(receipt.lot_code, actor_role=current_user.role)
    resp = templates.TemplateResponse(
        request=request,
        name="warehouse/receipt_form.html",
        context={
            "active_tab": "warehouse_lots",
            "current_user": current_user,
            "lot": lot_detail,
            "receipt": receipt,
            "form_data": {},
            "error_message": None,
            "is_edit": True,
        },
    )
    apply_no_cache_headers(resp)
    return resp


@router.post(
    "/warehouse-lots/{lot_code}/receipts/{receipt_code}/update",
    response_class=HTMLResponse,
)
async def update_inbound_receipt_submit(
    lot_code: str,
    receipt_code: str,
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseInboundService = Depends(_get_inbound_service),
    lot_service: WarehouseService = Depends(_get_warehouse_service),
):
    receipt = service.get_receipt_detail(receipt_code, actor_role=current_user.role)
    lot_detail = lot_service.get_lot_detail(receipt.lot_code, actor_role=current_user.role)
    form = await request.form()
    raw_map: Dict[str, str] = {
        k: v for k, v in form.items() if isinstance(v, str)
    }

    try:
        payload, raw_map = _build_draft_payload_from_form(form, lot_detail.lines)
        evidence_pair = await _extract_evidence_upload(form)
        updated = service.update_draft_receipt(
            receipt_code,
            payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            evidence_file=evidence_pair,
        )
        return RedirectResponse(
            url=f"/warehouse-lots/{updated.lot_code}/receipts/{updated.receipt_code}?updated=1",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except (ValueError, ValidationError, BusinessRuleViolationError, ConflictError) as exc:
        err_msg = _extract_error_msg(exc)
        http_code = (
            status.HTTP_409_CONFLICT
            if isinstance(exc, ConflictError)
            else status.HTTP_400_BAD_REQUEST
        )
        resp = templates.TemplateResponse(
            request=request,
            name="warehouse/receipt_form.html",
            context={
                "active_tab": "warehouse_lots",
                "current_user": current_user,
                "lot": lot_detail,
                "receipt": receipt,
                "form_data": raw_map,
                "error_message": err_msg,
                "is_edit": True,
            },
            status_code=http_code,
        )
        apply_no_cache_headers(resp)
        return resp


@router.post(
    "/warehouse-lots/{lot_code}/receipts/{receipt_code}/cancel",
    response_class=HTMLResponse,
)
async def cancel_inbound_receipt_submit(
    lot_code: str,
    receipt_code: str,
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseInboundService = Depends(_get_inbound_service),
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
            InboundReceiptCancelRequest(
                version=version_val, cancel_reason=reason_raw
            ),
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
        return RedirectResponse(
            url=f"/warehouse-lots/{cancelled.lot_code}/receipts/{cancelled.receipt_code}?cancelled=1",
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
            name="warehouse/receipt_detail.html",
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


@router.get("/warehouse-lots/{lot_code}/receipts/{receipt_code}/evidence")
def download_inbound_receipt_evidence_ssr(
    lot_code: str,
    receipt_code: str,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseInboundService = Depends(_get_inbound_service),
):
    receipt = service.get_receipt_detail(receipt_code, actor_role=current_user.role)
    if receipt.lot_code != lot_code.strip().upper():
        raise EntityNotFoundError(
            f"Phiếu nhập '{receipt.receipt_code}' không thuộc lô '{lot_code.strip().upper()}'."
        )
    full_path, orig_name, mime_type = service.get_evidence_file(
        receipt_code, actor_role=current_user.role
    )
    return FileResponse(
        path=full_path,
        media_type=mime_type,
        filename=orig_name,
        content_disposition_type="inline",
    )
