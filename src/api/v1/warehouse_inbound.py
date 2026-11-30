from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.schemas.warehouse_inbound import (
    InboundReceiptCancelRequest,
    InboundReceiptConfirmRequest,
    InboundReceiptDetail,
    InboundReceiptDraftRequest,
    InboundReceiptSummaryItem,
)
from src.services.warehouse_inbound_service import WarehouseInboundService

router = APIRouter(
    prefix="/warehouse", tags=["Transshipment Warehouse Inbound (WHS-02)"]
)

_READ_ROLES = [
    UserRole.WHS.value,
    UserRole.SAL.value,
    UserRole.MGR.value,
]


def _get_inbound_service(db: Session = Depends(get_db)) -> WarehouseInboundService:
    return WarehouseInboundService(db)


@router.get(
    "/lots/{lot_code}/inbound-receipts",
    response_model=ApiResponse[List[InboundReceiptSummaryItem]],
    summary="Danh sách phiếu nhập kho của một lô (WHS/SAL/MGR/DSP)",
)
def list_lot_inbound_receipts_api(
    lot_code: str,
    status: Optional[str] = Query(default=None),
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseInboundService = Depends(_get_inbound_service),
):
    items = service.list_lot_receipts(
        lot_code, actor_role=current_user.role, status_filter=status
    )
    return ApiResponse[List[InboundReceiptSummaryItem]](
        success=True,
        data=items,
        error=None,
        meta={"total": len(items)},
    )


@router.post(
    "/lots/{lot_code}/inbound-receipts",
    response_model=ApiResponse[InboundReceiptDetail],
    status_code=201,
    summary="Lập phiếu nhập nháp DRAFT cho lô kho (WHS)",
)
def create_inbound_receipt_draft_api(
    lot_code: str,
    payload: InboundReceiptDraftRequest,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseInboundService = Depends(_get_inbound_service),
):
    detail = service.create_draft_receipt(
        lot_code,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[InboundReceiptDetail](
        success=True,
        data=detail,
        error=None,
        meta={"receipt_code": detail.receipt_code},
    )


@router.get(
    "/inbound-receipts/{receipt_code}",
    response_model=ApiResponse[InboundReceiptDetail],
    summary="Chi tiết phiếu nhập kho (WHS/SAL/MGR/DSP)",
)
def get_inbound_receipt_detail_api(
    receipt_code: str,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseInboundService = Depends(_get_inbound_service),
):
    detail = service.get_receipt_detail(receipt_code, actor_role=current_user.role)
    return ApiResponse[InboundReceiptDetail](
        success=True,
        data=detail,
        error=None,
    )


@router.post(
    "/inbound-receipts/{receipt_code}/confirm",
    response_model=ApiResponse[InboundReceiptDetail],
    summary="Xác nhận phiếu nhập DRAFT -> POSTED, tăng tồn một lần và chống lặp (WHS)",
)
def confirm_inbound_receipt_api(
    receipt_code: str,
    payload: InboundReceiptConfirmRequest,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseInboundService = Depends(_get_inbound_service),
):
    detail = service.confirm_receipt(
        receipt_code,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[InboundReceiptDetail](
        success=True,
        data=detail,
        error=None,
        meta={"idempotent_replay": detail.idempotent_replay},
    )


@router.put(
    "/inbound-receipts/{receipt_code}",
    response_model=ApiResponse[InboundReceiptDetail],
    summary="Cập nhật phiếu nhập nháp DRAFT (WHS)",
)
def update_inbound_receipt_draft_api(
    receipt_code: str,
    payload: InboundReceiptDraftRequest,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseInboundService = Depends(_get_inbound_service),
):
    detail = service.update_draft_receipt(
        receipt_code,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[InboundReceiptDetail](
        success=True,
        data=detail,
        error=None,
    )


@router.post(
    "/inbound-receipts/{receipt_code}/evidence",
    response_model=ApiResponse[InboundReceiptDetail],
    summary="Tải lên hoặc thay thế chứng từ chênh lệch PDF/JPG/PNG <= 5 MB cho phiếu DRAFT (WHS)",
)
async def upload_inbound_receipt_evidence_api(
    receipt_code: str,
    version: int = Form(...),
    file: UploadFile = File(...),
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseInboundService = Depends(_get_inbound_service),
):
    raw_bytes = await file.read()
    detail = service.attach_draft_evidence(
        receipt_code,
        filename=file.filename,
        file_bytes=raw_bytes,
        version=version,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[InboundReceiptDetail](
        success=True,
        data=detail,
        error=None,
    )


@router.get(
    "/inbound-receipts/{receipt_code}/evidence",
    summary="Tải xuống chứng từ chênh lệch đã bảo vệ quyền (WHS/SAL/MGR/DSP)",
)
def download_inbound_receipt_evidence_api(
    receipt_code: str,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseInboundService = Depends(_get_inbound_service),
):
    full_path, orig_name, mime_type = service.get_evidence_file(
        receipt_code, actor_role=current_user.role
    )
    return FileResponse(
        path=full_path,
        media_type=mime_type,
        filename=orig_name,
        content_disposition_type="inline",
    )


@router.post(
    "/inbound-receipts/{receipt_code}/cancel",
    response_model=ApiResponse[InboundReceiptDetail],
    summary="Hủy phiếu nhập nháp DRAFT -> CANCELLED (WHS)",
)
def cancel_inbound_receipt_draft_api(
    receipt_code: str,
    payload: InboundReceiptCancelRequest,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseInboundService = Depends(_get_inbound_service),
):
    detail = service.cancel_draft_receipt(
        receipt_code,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[InboundReceiptDetail](
        success=True,
        data=detail,
        error=None,
    )
