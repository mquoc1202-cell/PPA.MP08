from typing import List, Optional
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.schemas.warehouse import (
    WarehouseLotAddLineRequest,
    WarehouseLotCompleteRequest,
    WarehouseLotCompletionReadiness,
    WarehouseLotCreateRequest,
    WarehouseLotDetail,
    WarehouseLotLineUpdateRequest,
    WarehouseLotSummaryItem,
    WarehouseLotUpdateRequest,
    WarehousePendingOrderItem,
)
from src.services.warehouse_service import WarehouseService

router = APIRouter(prefix="/warehouse", tags=["Transshipment Warehouse (WHS-01)"])

_READ_ROLES = [
    UserRole.WHS.value,
    UserRole.SAL.value,
    UserRole.MGR.value,
]


def _get_warehouse_service(db: Session = Depends(get_db)) -> WarehouseService:
    return WarehouseService(db)


@router.get(
    "/orders-pending",
    response_model=ApiResponse[List[WarehousePendingOrderItem]],
    summary="Danh sách đơn kho CONFIRMED/IN_PROGRESS chờ chuẩn bị lô (WHS/SAL/MGR/DSP)",
)
def list_pending_warehouse_orders_api(
    search: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=50),
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseService = Depends(_get_warehouse_service),
):
    items, total = service.list_pending_warehouse_orders(
        actor_role=current_user.role, search=search, page=page, page_size=page_size
    )
    total_pages = max(1, (total + page_size - 1) // page_size)
    return ApiResponse[List[WarehousePendingOrderItem]](
        success=True,
        data=items,
        error=None,
        meta={"total": total, "page": page, "page_size": page_size, "total_pages": total_pages},
    )


@router.get(
    "/lots",
    response_model=ApiResponse[List[WarehouseLotSummaryItem]],
    summary="Danh sách hồ sơ lô kho phân trang, lọc trạng thái & tìm kiếm (NFR-06)",
)
def list_warehouse_lots_api(
    status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=50),
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseService = Depends(_get_warehouse_service),
):
    items, total = service.list_warehouse_lots(
        actor_role=current_user.role,
        status=status,
        search=search,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, (total + page_size - 1) // page_size)
    return ApiResponse[List[WarehouseLotSummaryItem]](
        success=True,
        data=items,
        error=None,
        meta={"total": total, "page": page, "page_size": page_size, "total_pages": total_pages},
    )


@router.get(
    "/lots/{lot_code}",
    response_model=ApiResponse[WarehouseLotDetail],
    summary="Chi tiết hồ sơ lô kho, yêu cầu bảo quản, dòng hàng & tổng hợp đơn vị đếm (WHS-01)",
)
def get_warehouse_lot_detail_api(
    lot_code: str,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseService = Depends(_get_warehouse_service),
):
    detail = service.get_lot_detail(lot_code, actor_role=current_user.role)
    return ApiResponse[WarehouseLotDetail](success=True, data=detail, error=None)


@router.post(
    "/lots",
    response_model=ApiResponse[WarehouseLotDetail],
    status_code=201,
    summary="WHS tạo hoặc chuẩn bị hồ sơ lô 1-1 từ đơn kho CONFIRMED với tồn = 0 (WHS-01)",
)
def create_or_prepare_warehouse_lot_api(
    payload: WarehouseLotCreateRequest,
    response: Response,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseService = Depends(_get_warehouse_service),
):
    detail = service.create_or_prepare_lot(
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    response.status_code = 200 if detail.idempotent_replay else 201
    return ApiResponse[WarehouseLotDetail](
        success=True,
        data=detail,
        error=None,
        meta={"idempotent_replay": detail.idempotent_replay},
    )


@router.patch(
    "/lots/{lot_code}",
    response_model=ApiResponse[WarehouseLotDetail],
    summary="WHS cập nhật yêu cầu bảo quản, ghi chú tiếp nhận hoặc lịch dự kiến lô (WHS-01)",
)
def update_warehouse_lot_api(
    lot_code: str,
    payload: WarehouseLotUpdateRequest,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseService = Depends(_get_warehouse_service),
):
    detail = service.update_lot_details(
        lot_code,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[WarehouseLotDetail](success=True, data=detail, error=None)


@router.post(
    "/lots/{lot_code}/lines",
    response_model=ApiResponse[WarehouseLotDetail],
    status_code=201,
    summary="WHS thêm dòng hàng mới vào hồ sơ lô (tồn ban đầu = 0, hỗ trợ khác đơn vị) (WHS-01)",
)
def add_warehouse_lot_line_api(
    lot_code: str,
    payload: WarehouseLotAddLineRequest,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseService = Depends(_get_warehouse_service),
):
    detail = service.add_lot_line(
        lot_code,
        payload,
        version=payload.version,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[WarehouseLotDetail](success=True, data=detail, error=None)


@router.patch(
    "/lots/{lot_code}/lines/{line_id}",
    response_model=ApiResponse[WarehouseLotDetail],
    summary="WHS cập nhật dòng hàng (khóa item_code & counting_unit sau phát sinh giao dịch) (WHS-01)",
)
def update_warehouse_lot_line_api(
    lot_code: str,
    line_id: int,
    payload: WarehouseLotLineUpdateRequest,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseService = Depends(_get_warehouse_service),
):
    detail = service.update_lot_line(
        lot_code,
        line_id,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[WarehouseLotDetail](success=True, data=detail, error=None)


@router.get(
    "/lots/{lot_code}/completion-readiness",
    response_model=ApiResponse[WarehouseLotCompletionReadiness],
    summary="Kiểm tra bảng sẵn sàng kết thúc dịch vụ kho & các việc tồn đọng (WHS-06)",
)
def get_warehouse_lot_completion_readiness_api(
    lot_code: str,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseService = Depends(_get_warehouse_service),
):
    readiness = service.get_completion_readiness(
        lot_code, actor_role=current_user.role
    )
    return ApiResponse[WarehouseLotCompletionReadiness](
        success=True, data=readiness, error=None
    )


@router.post(
    "/lots/{lot_code}/complete",
    response_model=ApiResponse[WarehouseLotDetail],
    summary="WHS xác nhận không còn đợt nhập và kết thúc dịch vụ kho (WHS-06)",
)
def complete_warehouse_lot_api(
    lot_code: str,
    payload: WarehouseLotCompleteRequest,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseService = Depends(_get_warehouse_service),
):
    detail = service.complete_lot(
        lot_code,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[WarehouseLotDetail](
        success=True,
        data=detail,
        error=None,
        meta={"idempotent_replay": detail.idempotent_replay},
    )
