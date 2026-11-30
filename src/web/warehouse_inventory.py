from datetime import date
from typing import Dict, Optional

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.core.security import apply_no_cache_headers, require_role
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.warehouse_inventory import AGE_DISCLAIMER, WarehouseInventoryFilter
from src.services.warehouse_inventory_service import WarehouseInventoryService

router = APIRouter(tags=["Warehouse Inventory Lookup Web SSR (WHS-04)"])
templates = Jinja2Templates(directory="src/templates")

_READ_ROLES = [
    UserRole.WHS.value,
    UserRole.SAL.value,
    UserRole.MGR.value,
    UserRole.DSP.value,
]


def _get_inventory_service(db: Session = Depends(get_db)) -> WarehouseInventoryService:
    return WarehouseInventoryService(db)


def _extract_error_msg(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return "; ".join(e.get("msg", "Tham số tìm kiếm không hợp lệ.") for e in exc.errors())
    return str(exc)


@router.get("/warehouse-inventory", response_class=HTMLResponse)
def warehouse_inventory_list_page(
    request: Request,
    lot_code: Optional[str] = None,
    customer_query: Optional[str] = None,
    inbound_from: Optional[str] = None,
    inbound_to: Optional[str] = None,
    status_param: Optional[str] = None,
    status_alias: Optional[str] = None,
    transport_order_code: Optional[str] = None,
    page: int = 1,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseInventoryService = Depends(_get_inventory_service),
):
    raw_status = request.query_params.get("status", status_param or status_alias)
    raw_filters: Dict[str, str] = {
        "lot_code": (lot_code or "").strip(),
        "customer_query": (customer_query or "").strip(),
        "inbound_from": (inbound_from or "").strip(),
        "inbound_to": (inbound_to or "").strip(),
        "status": (raw_status or "").strip(),
        "transport_order_code": (transport_order_code or "").strip(),
    }

    error_message: Optional[str] = None
    items = []
    total = 0
    total_pages = 1
    http_status = status.HTTP_200_OK

    try:
        parsed_from = date.fromisoformat(raw_filters["inbound_from"]) if raw_filters["inbound_from"] else None
        parsed_to = date.fromisoformat(raw_filters["inbound_to"]) if raw_filters["inbound_to"] else None
        filter_obj = WarehouseInventoryFilter(
            lot_code=raw_filters["lot_code"] or None,
            customer_query=raw_filters["customer_query"] or None,
            inbound_from=parsed_from,
            inbound_to=parsed_to,
            status=raw_filters["status"] or None,
            transport_order_code=raw_filters["transport_order_code"] or None,
            page=max(1, page),
            page_size=15,
        )
        items, total = service.search_inventory(filter_obj, actor_role=current_user.role)
        total_pages = service.total_pages(total, filter_obj.page_size)
    except (ValidationError, BusinessRuleViolationError, ValueError) as exc:
        error_message = _extract_error_msg(exc)
        http_status = status.HTTP_400_BAD_REQUEST

    resp = templates.TemplateResponse(
        request,
        "warehouse/inventory_list.html",
        {
            "current_user": current_user,
            "items": items,
            "total": total,
            "page": max(1, page),
            "total_pages": total_pages,
            "filters": raw_filters,
            "age_disclaimer": AGE_DISCLAIMER,
            "error_message": error_message,
        },
        status_code=http_status,
    )
    apply_no_cache_headers(resp)
    return resp


@router.get("/warehouse-inventory/{lot_code}", response_class=HTMLResponse)
def warehouse_inventory_detail_page(
    request: Request,
    lot_code: str,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseInventoryService = Depends(_get_inventory_service),
):
    try:
        detail = service.get_inventory_detail(lot_code, actor_role=current_user.role)
    except EntityNotFoundError as exc:
        resp = templates.TemplateResponse(
            request,
            "error/404.html",
            {"current_user": current_user, "error": str(exc)},
            status_code=status.HTTP_404_NOT_FOUND,
        )
        apply_no_cache_headers(resp)
        return resp

    resp = templates.TemplateResponse(
        request,
        "warehouse/inventory_detail.html",
        {
            "current_user": current_user,
            "detail": detail,
        },
    )
    apply_no_cache_headers(resp)
    return resp
