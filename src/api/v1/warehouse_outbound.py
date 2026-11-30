from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.schemas.warehouse_outbound import (
    OutboundReceiptCancelRequest,
    OutboundReceiptConfirmRequest,
    OutboundReceiptDetail,
    OutboundReceiptDraftRequest,
    OutboundReceiptSummaryItem,
    OutboundTransportSummary,
)
from src.services.warehouse_outbound_service import WarehouseOutboundService

router = APIRouter(
    prefix="/warehouse", tags=["Transshipment Warehouse Outbound (WHS-03)"]
)

_READ_ROLES = [
    UserRole.WHS.value,
    UserRole.SAL.value,
    UserRole.MGR.value,
]


def _get_outbound_service(db: Session = Depends(get_db)) -> WarehouseOutboundService:
    return WarehouseOutboundService(db)


@router.get(
    "/lots/{lot_code}/outbound-receipts",
    response_model=ApiResponse[List[OutboundReceiptSummaryItem]],
    summary="Danh sách phiếu xuất kho của một lô (WHS/SAL/MGR/DSP)",
)
def list_lot_outbound_receipts_api(
    lot_code: str,
    status: Optional[str] = Query(default=None),
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseOutboundService = Depends(_get_outbound_service),
):
    items = service.list_lot_outbound_receipts(
        lot_code, actor_role=current_user.role, status_filter=status
    )
    return ApiResponse[List[OutboundReceiptSummaryItem]](
        success=True,
        data=items,
        error=None,
        meta={"total": len(items)},
    )


@router.post(
    "/lots/{lot_code}/outbound-receipts",
    response_model=ApiResponse[OutboundReceiptDetail],
    status_code=201,
    summary="Lập phiếu xuất nháp DRAFT không giữ tồn cho lô kho (WHS)",
)
def create_outbound_receipt_draft_api(
    lot_code: str,
    payload: OutboundReceiptDraftRequest,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseOutboundService = Depends(_get_outbound_service),
):
    detail = service.create_draft_receipt(
        lot_code,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[OutboundReceiptDetail](
        success=True,
        data=detail,
        error=None,
        meta={"receipt_code": detail.receipt_code},
    )


@router.get(
    "/outbound-receipts/{receipt_code}",
    response_model=ApiResponse[OutboundReceiptDetail],
    summary="Chi tiết phiếu xuất kho (WHS/SAL/MGR/DSP)",
)
def get_outbound_receipt_detail_api(
    receipt_code: str,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseOutboundService = Depends(_get_outbound_service),
):
    detail = service.get_receipt_detail(receipt_code, actor_role=current_user.role)
    return ApiResponse[OutboundReceiptDetail](
        success=True,
        data=detail,
        error=None,
    )


@router.post(
    "/outbound-receipts/{receipt_code}/confirm",
    response_model=ApiResponse[OutboundReceiptDetail],
    summary="Xác nhận phiếu xuất DRAFT -> POSTED, trừ tồn một lần và chống tồn âm (WHS)",
)
def confirm_outbound_receipt_api(
    receipt_code: str,
    payload: OutboundReceiptConfirmRequest,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseOutboundService = Depends(_get_outbound_service),
):
    detail = service.confirm_receipt(
        receipt_code,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[OutboundReceiptDetail](
        success=True,
        data=detail,
        error=None,
        meta={"idempotent_replay": detail.idempotent_replay},
    )


@router.get(
    "/lots/{lot_code}/outbound-transport-candidates",
    response_model=ApiResponse[List[OutboundTransportSummary]],
    summary="Danh sách đơn vận tải (FREIGHT) đủ điều kiện liên kết với phiếu xuất của lô (WHS/SAL/MGR/DSP)",
)
def list_outbound_transport_candidates_api(
    lot_code: str,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseOutboundService = Depends(_get_outbound_service),
):
    items = service.list_transport_candidates(lot_code, actor_role=current_user.role)
    return ApiResponse[List[OutboundTransportSummary]](
        success=True,
        data=items,
        error=None,
        meta={"total": len(items)},
    )


@router.put(
    "/outbound-receipts/{receipt_code}",
    response_model=ApiResponse[OutboundReceiptDetail],
    summary="Cập nhật phiếu xuất nháp DRAFT (WHS)",
)
def update_outbound_receipt_draft_api(
    receipt_code: str,
    payload: OutboundReceiptDraftRequest,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseOutboundService = Depends(_get_outbound_service),
):
    detail = service.update_draft_receipt(
        receipt_code,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[OutboundReceiptDetail](
        success=True,
        data=detail,
        error=None,
    )


@router.post(
    "/outbound-receipts/{receipt_code}/cancel",
    response_model=ApiResponse[OutboundReceiptDetail],
    summary="Hủy phiếu xuất nháp DRAFT -> CANCELLED (WHS)",
)
def cancel_outbound_receipt_draft_api(
    receipt_code: str,
    payload: OutboundReceiptCancelRequest,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseOutboundService = Depends(_get_outbound_service),
):
    detail = service.cancel_draft_receipt(
        receipt_code,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[OutboundReceiptDetail](
        success=True,
        data=detail,
        error=None,
    )
