from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.schemas.order_cancellation import (
    OrderCancellationConfirmRequest,
    OrderCancellationProposalRequest,
    OrderCancellationRejectRequest,
    OrderCancellationRequestItem,
)
from src.schemas.service_order import ServiceOrderDetail
from src.services.order_cancellation_service import OrderCancellationService

router = APIRouter(prefix="/sales", tags=["Pre-Execution Order Cancellation API (SAL-09)"])


def _get_cancellation_service(db: Session = Depends(get_db)) -> OrderCancellationService:
    return OrderCancellationService(db)


@router.post(
    "/orders/{order_code}/cancel-requests",
    response_model=ApiResponse[OrderCancellationRequestItem],
    status_code=status.HTTP_201_CREATED,
    summary="SAL gửi đề xuất hủy đơn trước thực hiện (TPL-SAL-002 / PENDING_REVIEW)",
)
def propose_order_cancellation_api(
    order_code: str,
    payload: OrderCancellationProposalRequest,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: OrderCancellationService = Depends(_get_cancellation_service),
):
    item = service.propose_cancellation(
        order_code,
        reason=payload.reason,
        impact_summary=payload.impact_summary,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[OrderCancellationRequestItem](success=True, data=item, error=None)


@router.post(
    "/orders/{order_code}/cancel",
    response_model=ApiResponse[ServiceOrderDetail],
    summary="MGR hủy đơn trước thực hiện nguyên tử (NFR-05 / BR-15 / BR-13)",
)
def cancel_order_api(
    order_code: str,
    payload: OrderCancellationConfirmRequest,
    current_user: UserSession = Depends(require_role([UserRole.MGR.value])),
    service: OrderCancellationService = Depends(_get_cancellation_service),
):
    detail = service.cancel_order(
        order_code,
        reason=payload.reason,
        version=payload.version,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[ServiceOrderDetail](success=True, data=detail, error=None)


@router.post(
    "/cancellations/{cancellation_code}/reject",
    response_model=ApiResponse[OrderCancellationRequestItem],
    summary="MGR từ chối đề xuất hủy đơn PENDING_REVIEW (NFR-01 / BR-17)",
)
def reject_cancellation_request_api(
    cancellation_code: str,
    payload: OrderCancellationRejectRequest,
    current_user: UserSession = Depends(require_role([UserRole.MGR.value])),
    service: OrderCancellationService = Depends(_get_cancellation_service),
):
    item = service.reject_cancellation_request(
        cancellation_code,
        review_notes=payload.review_notes,
        version=payload.version,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[OrderCancellationRequestItem](success=True, data=item, error=None)

