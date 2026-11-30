from datetime import date
from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import BusinessRuleViolationError
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.schemas.service_order import (
    ConfirmQuoteOrderRequest,
    ServiceOrderContactNoteUpdateRequest,
    ServiceOrderDetail,
    ServiceOrderSummaryItem,
)
from src.services.service_order_service import ServiceOrderService

router = APIRouter(prefix="/sales", tags=["Sales Service Orders API (SAL-06)"])


def _get_order_service(db: Session = Depends(get_db)) -> ServiceOrderService:
    return ServiceOrderService(db)


@router.post(
    "/quotes/{quote_code}/confirm-order",
    response_model=ApiResponse[ServiceOrderDetail],
    status_code=status.HTTP_201_CREATED,
    summary="Xác nhận báo giá và tạo đơn dịch vụ CONFIRMED + bản ghi vận hành (SAL only)",
)
async def confirm_quote_order_api(
    quote_code: str,
    response: Response,
    payment_due_date: date = Form(...),
    quote_version: int = Form(..., ge=1),
    committed_schedule_summary: Optional[str] = Form(default=None),
    contact_channel: str = Form("EMAIL"),
    actual_feedback_at: Optional[str] = Form(default=None),
    feedback_content: Optional[str] = Form(default=None),
    shipper_name: Optional[str] = Form(default=None),
    shipper_phone: Optional[str] = Form(default=None),
    consignee_name: Optional[str] = Form(default=None),
    consignee_phone: Optional[str] = Form(default=None),
    evidence_file: Optional[UploadFile] = File(default=None),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: ServiceOrderService = Depends(_get_order_service),
):
    try:
        validated = ConfirmQuoteOrderRequest(
            payment_due_date=payment_due_date,
            quote_version=quote_version,
            committed_schedule_summary=committed_schedule_summary,
            contact_channel=contact_channel,
            actual_feedback_at=actual_feedback_at,
            feedback_content=feedback_content,
            shipper_name=shipper_name,
            shipper_phone=shipper_phone,
            consignee_name=consignee_name,
            consignee_phone=consignee_phone,
        )
    except Exception as exc:
        raise BusinessRuleViolationError(f"Dữ liệu xác nhận đơn không hợp lệ: {exc}") from exc

    file_name: Optional[str] = None
    file_bytes: Optional[bytes] = None
    if evidence_file is not None and (evidence_file.filename or "").strip():
        file_name = evidence_file.filename
        file_bytes = await evidence_file.read()

    detail = service.confirm_quote_and_create_order(
        quote_code,
        payment_due_date=validated.payment_due_date,
        quote_version=validated.quote_version,
        committed_schedule_summary=validated.committed_schedule_summary,
        contact_channel=validated.contact_channel,
        actual_feedback_at=validated.actual_feedback_at,
        feedback_content=validated.feedback_content,
        evidence_filename=file_name,
        evidence_bytes=file_bytes,
        shipper_name=validated.shipper_name,
        shipper_phone=validated.shipper_phone,
        consignee_name=validated.consignee_name,
        consignee_phone=validated.consignee_phone,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    if detail.idempotent_replay:
        response.status_code = status.HTTP_200_OK
    return ApiResponse[ServiceOrderDetail](success=True, data=detail, error=None)


@router.get(
    "/orders",
    response_model=ApiResponse[List[ServiceOrderSummaryItem]],
    summary="Danh sách đơn dịch vụ đã xác nhận & tình trạng thanh toán/vận hành (SAL + MGR)",
)
def list_orders_api(
    service_type: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    payment_status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=100),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.MGR.value])),
    service: ServiceOrderService = Depends(_get_order_service),
):
    items, total = service.list_orders(
        service_type=service_type,
        status=status_filter,
        payment_status=payment_status,
        search=search,
        page=page,
        page_size=page_size,
        actor_role=current_user.role,
    )
    return ApiResponse[List[ServiceOrderSummaryItem]](
        success=True,
        data=items,
        error=None,
        meta={"page": page, "page_size": page_size, "total_items": total},
    )


@router.get(
    "/orders/{order_code}",
    response_model=ApiResponse[ServiceOrderDetail],
    summary="Chi tiết theo dõi đơn, phân công, mốc thực tế và công nợ BR-13 (SAL + MGR)",
)
def get_order_detail_api(
    order_code: str,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.MGR.value])),
    service: ServiceOrderService = Depends(_get_order_service),
):
    detail = service.get_order_detail(order_code, actor_role=current_user.role)
    return ApiResponse[ServiceOrderDetail](success=True, data=detail, error=None)


@router.put(
    "/orders/{order_code}/contact-notes",
    response_model=ApiResponse[ServiceOrderDetail],
    summary="Cập nhật ghi chú liên hệ chăm sóc khách hàng trên đơn với khóa lạc quan (SAL only)",
)
def update_order_contact_notes_api(
    order_code: str,
    payload: ServiceOrderContactNoteUpdateRequest,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: ServiceOrderService = Depends(_get_order_service),
):
    detail = service.update_contact_notes(
        order_code,
        contact_notes=payload.contact_notes,
        contact_channel=payload.contact_channel,
        entry_type=payload.entry_type,
        actual_contact_at=payload.actual_contact_at,
        reason=payload.reason,
        impact_summary=payload.impact_summary,
        version=payload.version,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[ServiceOrderDetail](success=True, data=detail, error=None)
