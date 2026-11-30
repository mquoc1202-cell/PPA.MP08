from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import ValidationError
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.schemas.warehouse_inventory import (
    AGE_DISCLAIMER,
    WarehouseInventoryDetail,
    WarehouseInventoryFilter,
    WarehouseInventorySummaryItem,
)
from src.services.warehouse_inventory_service import WarehouseInventoryService

router = APIRouter(
    prefix="/warehouse/inventory",
    tags=["Warehouse Inventory & Transport Lookup (WHS-04)"],
)

_READ_ROLES = [
    UserRole.WHS.value,
    UserRole.SAL.value,
    UserRole.MGR.value,
    UserRole.DSP.value,
]


def _get_inventory_service(db: Session = Depends(get_db)) -> WarehouseInventoryService:
    return WarehouseInventoryService(db)


@router.get(
    "",
    response_model=ApiResponse[List[WarehouseInventorySummaryItem]],
    summary="Tra cứu đa tiêu chí tồn kho và liên kết vận tải (WHS/DSP/SAL/MGR)",
)
def search_warehouse_inventory_api(
    lot_code: Optional[str] = Query(default=None),
    customer_query: Optional[str] = Query(default=None),
    inbound_from: Optional[date] = Query(default=None),
    inbound_to: Optional[date] = Query(default=None),
    status_param: Optional[str] = Query(default=None, alias="status"),
    transport_order_code: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=50),
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseInventoryService = Depends(_get_inventory_service),
):
    try:
        filters = WarehouseInventoryFilter(
            lot_code=lot_code,
            customer_query=customer_query,
            inbound_from=inbound_from,
            inbound_to=inbound_to,
            status=status_param,
            transport_order_code=transport_order_code,
            page=page,
            page_size=page_size,
        )
    except ValidationError as exc:
        msgs = "; ".join(e.get("msg", "Tham số tra cứu không hợp lệ.") for e in exc.errors())
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msgs,
        ) from exc

    items, total = service.search_inventory(filters, actor_role=current_user.role)
    return ApiResponse[List[WarehouseInventorySummaryItem]](
        success=True,
        data=items,
        error=None,
        meta={
            "total": total,
            "page": filters.page,
            "page_size": filters.page_size,
            "total_pages": service.total_pages(total, filters.page_size),
            "age_disclaimer": AGE_DISCLAIMER,
        },
    )


@router.get(
    "/{lot_code}",
    response_model=ApiResponse[WarehouseInventoryDetail],
    summary="Đối chiếu chi tiết tồn kho, tuổi lô, chứng từ nhập/xuất & vận tải (WHS/DSP/SAL/MGR)",
)
def get_warehouse_inventory_detail_api(
    lot_code: str,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseInventoryService = Depends(_get_inventory_service),
):
    detail = service.get_inventory_detail(lot_code, actor_role=current_user.role)
    return ApiResponse[WarehouseInventoryDetail](
        success=True,
        data=detail,
        error=None,
        meta={"age_disclaimer": AGE_DISCLAIMER},
    )
