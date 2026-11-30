from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.schemas.customer import (
    CustomerCreateRequest,
    CustomerDetail,
    CustomerStatusRequest,
    CustomerSummary,
    CustomerUpdateRequest,
)
from src.services.customer_service import (
    ConcurrencyConflictError,
    CustomerService,
    DuplicateCustomerDetectedError,
)

router = APIRouter(prefix="/sales/customers", tags=["Sales Customers API (SAL-01)"])


def _get_customer_service(db: Session = Depends(get_db)) -> CustomerService:
    return CustomerService(db)


@router.get(
    "",
    response_model=ApiResponse[List[CustomerSummary]],
    summary="Danh sách hồ sơ khách hàng (SAL thao tác, MGR chỉ đọc)",
)
def list_sales_customers_api(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    customer_type: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=100),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.MGR.value])),
    service: CustomerService = Depends(_get_customer_service),
):
    items, total = service.list_customers(
        status=status_filter,
        customer_type=customer_type,
        search=search,
        page=page,
        page_size=page_size,
    )
    return ApiResponse[List[CustomerSummary]](
        success=True,
        data=items,
        error=None,
        meta={"page": page, "page_size": page_size, "total_items": total},
    )


@router.post(
    "",
    response_model=ApiResponse[CustomerDetail],
    status_code=status.HTTP_201_CREATED,
    summary="Tạo hồ sơ khách hàng mới (SAL only, chống tự gộp trùng SĐT/email)",
)
def create_sales_customer_api(
    payload: CustomerCreateRequest,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: CustomerService = Depends(_get_customer_service),
):
    try:
        detail = service.create_customer(
            payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
        )
        return ApiResponse[CustomerDetail](success=True, data=detail, error=None)
    except DuplicateCustomerDetectedError as exc:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "success": False,
                "data": {
                    "code": "DUPLICATE_CUSTOMER_DETECTED",
                    "duplicate_candidates": [c.model_dump() for c in exc.duplicate_candidates],
                },
                "error": exc.message,
                "meta": {},
            },
        )


@router.get(
    "/{customer_id}",
    response_model=ApiResponse[CustomerDetail],
    summary="Chi tiết hồ sơ khách hàng, yêu cầu/đơn liên quan & audit BR-17 (SAL + MGR)",
)
def get_sales_customer_detail_api(
    customer_id: int,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.MGR.value])),
    service: CustomerService = Depends(_get_customer_service),
):
    detail = service.get_customer_detail(customer_id)
    return ApiResponse[CustomerDetail](success=True, data=detail, error=None)


@router.put(
    "/{customer_id}",
    response_model=ApiResponse[CustomerDetail],
    summary="Cập nhật hồ sơ khách hàng với optimistic version lock (SAL only)",
)
def update_sales_customer_api(
    customer_id: int,
    payload: CustomerUpdateRequest,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: CustomerService = Depends(_get_customer_service),
):
    try:
        detail = service.update_customer(
            customer_id,
            payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
        )
        return ApiResponse[CustomerDetail](success=True, data=detail, error=None)
    except DuplicateCustomerDetectedError as exc:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "success": False,
                "data": {
                    "code": "DUPLICATE_CUSTOMER_DETECTED",
                    "duplicate_candidates": [c.model_dump() for c in exc.duplicate_candidates],
                },
                "error": exc.message,
                "meta": {},
            },
        )
    except ConcurrencyConflictError as exc:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "success": False,
                "data": {"code": "CONCURRENCY_CONFLICT"},
                "error": exc.message,
                "meta": {},
            },
        )


@router.patch(
    "/{customer_id}/status",
    response_model=ApiResponse[CustomerDetail],
    summary="Ngừng hoạt động (INACTIVE) hoặc kích hoạt lại (ACTIVE) kèm lý do BR-17 (SAL only)",
)
def change_sales_customer_status_api(
    customer_id: int,
    payload: CustomerStatusRequest,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: CustomerService = Depends(_get_customer_service),
):
    detail = service.change_status(
        customer_id,
        payload.status,
        payload.reason,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
    )
    return ApiResponse[CustomerDetail](success=True, data=detail, error=None)
