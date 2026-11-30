from datetime import date
import math
from typing import List, Optional
from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.schemas.payment_receivable import (
    CancellationExceptionItem,
    CreateCancellationExceptionRequest,
    DueDateChangeItem,
    ReceivableCoordinationItem,
    ReceivableDetail,
    ReceivableSummaryItem,
    UpdatePaymentDueDateRequest,
)
from src.services.receivable_service import ReceivableService

router = APIRouter(prefix="/finance", tags=["Payment Receivables (PAY-01)"])

_FULL_READ_ROLES = [
    UserRole.FIN.value,
    UserRole.SAL.value,
    UserRole.MGR.value,
]
_COORDINATION_ROLES = [
    UserRole.FIN.value,
    UserRole.SAL.value,
    UserRole.MGR.value,
    UserRole.DSP.value,
    UserRole.WHS.value,
]


def _get_receivable_service(db: Session = Depends(get_db)) -> ReceivableService:
    return ReceivableService(db)


@router.get(
    "/receivables",
    response_model=ApiResponse[List[ReceivableSummaryItem]],
    summary="Danh sách tra cứu công nợ theo đơn, bộ lọc đa chiều & tổng hợp (FIN/SAL/MGR)",
)
def list_receivables_api(
    customer_id: Optional[int] = Query(default=None, ge=1),
    service_type: Optional[str] = Query(default=None),
    payment_status: Optional[str] = Query(default=None),
    order_status: Optional[str] = Query(default=None),
    due_date_from: Optional[date] = Query(default=None),
    due_date_to: Optional[date] = Query(default=None),
    overdue_only: Optional[bool] = Query(default=None),
    include_cancelled: bool = Query(default=False),
    search: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=100),
    current_user: UserSession = Depends(require_role(_FULL_READ_ROLES)),
    service: ReceivableService = Depends(_get_receivable_service),
):
    items, totals, total = service.list_receivables(
        actor_role=current_user.role,
        customer_id=customer_id,
        service_type=service_type,
        payment_status=payment_status,
        order_status=order_status,
        due_date_from=due_date_from,
        due_date_to=due_date_to,
        overdue_only=overdue_only,
        include_cancelled=include_cancelled,
        search=search,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total else 1
    return ApiResponse[List[ReceivableSummaryItem]](
        success=True,
        data=items,
        error=None,
        meta={
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages,
            "summary_totals": totals.model_dump(),
        },
    )


@router.get(
    "/receivables/{order_code}",
    response_model=ApiResponse[ReceivableDetail],
    summary="Chi tiết xác định khoản phải thu, phụ phí APPROVED/PENDING và báo giá chốt (FIN/SAL/MGR)",
)
def get_receivable_detail_api(
    order_code: str,
    current_user: UserSession = Depends(require_role(_FULL_READ_ROLES)),
    service: ReceivableService = Depends(_get_receivable_service),
):
    detail = service.get_receivable_detail(order_code, actor_role=current_user.role)
    return ApiResponse[ReceivableDetail](success=True, data=detail, error=None)


@router.get(
    "/receivables/{order_code}/coordination",
    response_model=ApiResponse[ReceivableCoordinationItem],
    summary="Thông tin phối hợp tối giản theo loại dịch vụ cho DSP/WHS (không lộ công nợ chi tiết)",
)
def get_receivable_coordination_api(
    order_code: str,
    current_user: UserSession = Depends(require_role(_COORDINATION_ROLES)),
    service: ReceivableService = Depends(_get_receivable_service),
):
    item = service.get_coordination_info(order_code, actor_role=current_user.role)
    return ApiResponse[ReceivableCoordinationItem](success=True, data=item, error=None)


@router.post(
    "/receivables/{order_code}/exceptions",
    response_model=ApiResponse[CancellationExceptionItem],
    status_code=status.HTTP_201_CREATED,
    summary="FIN phê duyệt hồ sơ nghĩa vụ tài chính ngoại lệ cho đơn CANCELLED (PAY-01)",
)
def create_cancellation_exception_api(
    order_code: str,
    payload: CreateCancellationExceptionRequest,
    response: Response,
    current_user: UserSession = Depends(require_role([UserRole.FIN.value])),
    service: ReceivableService = Depends(_get_receivable_service),
):
    item = service.create_cancellation_exception(
        order_code,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    response.status_code = (
        status.HTTP_200_OK if item.idempotent_replay else status.HTTP_201_CREATED
    )
    return ApiResponse[CancellationExceptionItem](
        success=True,
        data=item,
        error=None,
        meta={"idempotent_replay": item.idempotent_replay},
    )


@router.patch(
    "/receivables/{order_code}/due-date",
    response_model=ApiResponse[DueDateChangeItem],
    status_code=status.HTTP_200_OK,
    summary="SAL hoặc FIN cập nhật ngày đến hạn thanh toán với lý do và audit (PAY-04 / BR-17)",
)
def update_receivable_due_date_api(
    order_code: str,
    payload: UpdatePaymentDueDateRequest,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.FIN.value])),
    service: ReceivableService = Depends(_get_receivable_service),
):
    item = service.update_payment_due_date(
        order_code,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[DueDateChangeItem](
        success=True,
        data=item,
        error=None,
        meta={"idempotent_replay": item.idempotent_replay},
    )
