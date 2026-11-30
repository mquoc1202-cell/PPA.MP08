from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile, status
from pydantic import ValidationError
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import BusinessRuleViolationError
from src.core.security import apply_no_cache_headers, require_role
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.schemas.payment_transaction import (
    PaymentTransactionItem,
    RecordPaymentRequest,
    ReversePaymentRequest,
)
from src.services.payment_service import PaymentService

router = APIRouter(prefix="/finance", tags=["Payment Collections (PAY-02)"])

_READ_ROLES = [
    UserRole.FIN.value,
    UserRole.SAL.value,
    UserRole.MGR.value,
]


def _get_payment_service(db: Session = Depends(get_db)) -> PaymentService:
    return PaymentService(db)


@router.get(
    "/orders/{order_code}/payments",
    response_model=ApiResponse[List[PaymentTransactionItem]],
    summary="Danh sách giao dịch thu tiền bất biến (POSTED) của một đơn dịch vụ (FIN/SAL/MGR)",
)
def list_order_payments_api(
    order_code: str,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: PaymentService = Depends(_get_payment_service),
):
    items = service.list_order_payments(order_code, actor_role=current_user.role)
    return ApiResponse[List[PaymentTransactionItem]](
        success=True,
        data=items,
        error=None,
        meta={"total": len(items)},
    )


@router.post(
    "/orders/{order_code}/payments",
    response_model=ApiResponse[PaymentTransactionItem],
    status_code=status.HTTP_201_CREATED,
    summary="FIN ghi nhận một lần thu tiền CASH hoặc BANK_TRANSFER cho đơn còn phải thu (PAY-02)",
)
async def record_payment_collection_api(
    order_code: str,
    response: Response,
    amount_vnd: str = Form(...),
    actual_paid_at: str = Form(...),
    payment_method: str = Form(...),
    reference_code: Optional[str] = Form(default=None),
    notes: Optional[str] = Form(default=None),
    idempotency_key: Optional[str] = Form(default=None),
    evidence_file: Optional[UploadFile] = File(default=None),
    current_user: UserSession = Depends(require_role([UserRole.FIN.value])),
    service: PaymentService = Depends(_get_payment_service),
):
    try:
        parsed_amount = int(amount_vnd.strip())
    except ValueError as exc:
        raise BusinessRuleViolationError(
            "Số tiền thu phải là số nguyên dương VND (> 0)."
        ) from exc

    try:
        parsed_dt = datetime.fromisoformat(actual_paid_at.strip())
    except ValueError as exc:
        raise BusinessRuleViolationError(
            "Thời điểm thực tế nhận tiền không đúng định dạng ngày giờ hợp lệ."
        ) from exc

    try:
        req_payload = RecordPaymentRequest(
            amount_vnd=parsed_amount,
            actual_paid_at=parsed_dt,
            payment_method=payment_method.strip().upper(),
            reference_code=reference_code,
            notes=notes,
            idempotency_key=idempotency_key,
        )
    except ValidationError as exc:
        msg = exc.errors()[0].get("msg", "Dữ liệu ghi nhận thu tiền chưa hợp lệ.")
        raise BusinessRuleViolationError(msg) from exc

    ev_filename: Optional[str] = None
    ev_bytes: Optional[bytes] = None
    if evidence_file is not None:
        raw = await evidence_file.read()
        if (evidence_file.filename and evidence_file.filename.strip()) or len(raw) > 0:
            ev_filename = evidence_file.filename
            ev_bytes = raw

    item = service.record_collection(
        order_code,
        req_payload,
        evidence_filename=ev_filename,
        evidence_bytes=ev_bytes,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    response.status_code = (
        status.HTTP_200_OK if item.idempotent_replay else status.HTTP_201_CREATED
    )
    return ApiResponse[PaymentTransactionItem](
        success=True,
        data=item,
        error=None,
        meta={"idempotent_replay": item.idempotent_replay},
    )


@router.get(
    "/payments/{transaction_code}",
    response_model=ApiResponse[PaymentTransactionItem],
    summary="Chi tiết một giao dịch thu tiền bất biến (FIN/SAL/MGR)",
)
def get_payment_detail_api(
    transaction_code: str,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: PaymentService = Depends(_get_payment_service),
):
    item = service.get_payment_detail(transaction_code, actor_role=current_user.role)
    return ApiResponse[PaymentTransactionItem](success=True, data=item, error=None)


@router.post(
    "/payments/{transaction_code}/reverse",
    response_model=ApiResponse[PaymentTransactionItem],
    status_code=status.HTTP_201_CREATED,
    summary="FIN đảo toàn phần một giao dịch thu tiền gốc POSTED nhập sai (PAY-03 / BR-14)",
)
def reverse_payment_collection_api(
    transaction_code: str,
    payload: ReversePaymentRequest,
    response: Response,
    current_user: UserSession = Depends(require_role([UserRole.FIN.value])),
    service: PaymentService = Depends(_get_payment_service),
):
    item = service.reverse_collection(
        transaction_code,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    response.status_code = (
        status.HTTP_200_OK if item.idempotent_replay else status.HTTP_201_CREATED
    )
    return ApiResponse[PaymentTransactionItem](
        success=True,
        data=item,
        error=None,
        meta={"idempotent_replay": item.idempotent_replay},
    )


@router.get(
    "/payments/{transaction_code}/evidence",
    summary="Tải tệp bằng chứng giao dịch thu tiền an toàn (nosniff + NFR-01/NFR-07)",
)
def download_payment_evidence_api(
    transaction_code: str,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: PaymentService = Depends(_get_payment_service),
):
    data, orig_name, mime_type = service.get_evidence_file(
        transaction_code, actor_role=current_user.role
    )
    resp = Response(
        content=data,
        media_type=mime_type,
        headers={
            "Content-Disposition": f'attachment; filename="{orig_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
    apply_no_cache_headers(resp)
    return resp
