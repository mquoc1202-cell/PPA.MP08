from datetime import datetime
from typing import Dict, Optional
import uuid

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import BusinessRuleViolationError, ConflictError, EntityNotFoundError
from src.core.security import apply_no_cache_headers, require_role
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.payment_transaction import RecordPaymentRequest, ReversePaymentRequest
from src.services.payment_service import PaymentService
from src.services.receivable_service import ReceivableService
from src.web.finance_receivables import _render_detail_response

router = APIRouter(tags=["Payment Collections Web SSR (PAY-02)"])

_READ_ROLES = [
    UserRole.FIN.value,
    UserRole.SAL.value,
    UserRole.MGR.value,
]


def _get_payment_service(db: Session = Depends(get_db)) -> PaymentService:
    return PaymentService(db)


def _get_receivable_service(db: Session = Depends(get_db)) -> ReceivableService:
    return ReceivableService(db)


@router.post("/finance/receivables/{order_code}/payments", response_class=HTMLResponse)
async def finance_record_payment_submit(
    request: Request,
    order_code: str,
    amount_vnd: str = Form(""),
    actual_paid_at: str = Form(""),
    payment_method: str = Form("BANK_TRANSFER"),
    reference_code: Optional[str] = Form(default=""),
    notes: Optional[str] = Form(default=""),
    idempotency_key: Optional[str] = Form(default=None),
    evidence_file: Optional[UploadFile] = File(default=None),
    current_user: UserSession = Depends(require_role([UserRole.FIN.value])),
    payment_service: PaymentService = Depends(_get_payment_service),
    receivable_service: ReceivableService = Depends(_get_receivable_service),
):
    code_norm = order_code.strip().upper()
    preserved: Dict[str, str] = {
        "amount_vnd": amount_vnd,
        "actual_paid_at": actual_paid_at,
        "payment_method": payment_method.strip().upper() if payment_method else "BANK_TRANSFER",
        "reference_code": reference_code or "",
        "notes": notes or "",
        "idempotency_key": idempotency_key or uuid.uuid4().hex,
    }
    try:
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

        req_payload = RecordPaymentRequest(
            amount_vnd=parsed_amount,
            actual_paid_at=parsed_dt,
            payment_method=preserved["payment_method"],
            reference_code=reference_code or None,
            notes=notes or None,
            idempotency_key=idempotency_key,
        )

        ev_filename: Optional[str] = None
        ev_bytes: Optional[bytes] = None
        if evidence_file is not None:
            raw = await evidence_file.read()
            if (evidence_file.filename and evidence_file.filename.strip()) or len(raw) > 0:
                ev_filename = evidence_file.filename
                ev_bytes = raw

        created = payment_service.record_collection(
            code_norm,
            req_payload,
            evidence_filename=ev_filename,
            evidence_bytes=ev_bytes,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except ValidationError as exc:
        return _render_detail_response(
            request,
            service=receivable_service,
            current_user=current_user,
            order_code=code_norm,
            http_status=status.HTTP_400_BAD_REQUEST,
            error_message=exc.errors()[0].get(
                "msg", "Dữ liệu ghi nhận thu tiền chưa hợp lệ."
            ),
            payment_form_data=preserved,
        )
    except BusinessRuleViolationError as exc:
        return _render_detail_response(
            request,
            service=receivable_service,
            current_user=current_user,
            order_code=code_norm,
            http_status=status.HTTP_400_BAD_REQUEST,
            error_message=exc.message,
            payment_form_data=preserved,
        )
    except ConflictError as exc:
        preserved["idempotency_key"] = uuid.uuid4().hex
        return _render_detail_response(
            request,
            service=receivable_service,
            current_user=current_user,
            order_code=code_norm,
            http_status=status.HTTP_409_CONFLICT,
            error_message=exc.message,
            payment_form_data=preserved,
        )

    redirect_url = (
        f"/finance/receivables/{code_norm}?payment_recorded=1&tx={created.transaction_code}"
    )
    if created.idempotent_replay:
        redirect_url += "&replay=1"
    return RedirectResponse(url=redirect_url, status_code=status.HTTP_303_SEE_OTHER)


@router.post("/finance/payments/{transaction_code}/reverse", response_class=HTMLResponse)
def finance_reverse_payment_submit(
    request: Request,
    transaction_code: str,
    order_code: str = Form(""),
    reason: str = Form(""),
    idempotency_key: Optional[str] = Form(default=None),
    current_user: UserSession = Depends(require_role([UserRole.FIN.value])),
    payment_service: PaymentService = Depends(_get_payment_service),
    receivable_service: ReceivableService = Depends(_get_receivable_service),
):
    tx_norm = transaction_code.strip().upper()
    resolved_order_code = order_code.strip().upper()
    if not resolved_order_code:
        try:
            detail_tx = payment_service.get_payment_detail(
                tx_norm, actor_role=current_user.role
            )
            resolved_order_code = detail_tx.order_code
        except EntityNotFoundError as exc:
            raise exc

    preserved: Dict[str, str] = {
        "transaction_code": tx_norm,
        "order_code": resolved_order_code,
        "reason": reason,
        "idempotency_key": idempotency_key or uuid.uuid4().hex,
    }
    try:
        req_payload = ReversePaymentRequest(
            reason=reason,
            idempotency_key=idempotency_key,
        )
        created = payment_service.reverse_collection(
            tx_norm,
            req_payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
        resolved_order_code = created.order_code or resolved_order_code
    except ValidationError as exc:
        return _render_detail_response(
            request,
            service=receivable_service,
            current_user=current_user,
            order_code=resolved_order_code,
            http_status=status.HTTP_400_BAD_REQUEST,
            error_message=exc.errors()[0].get(
                "msg", "Lý do đảo khoản thu chưa hợp lệ."
            ),
            reversal_form_data=preserved,
        )
    except BusinessRuleViolationError as exc:
        return _render_detail_response(
            request,
            service=receivable_service,
            current_user=current_user,
            order_code=resolved_order_code,
            http_status=status.HTTP_400_BAD_REQUEST,
            error_message=exc.message,
            reversal_form_data=preserved,
        )
    except ConflictError as exc:
        preserved["idempotency_key"] = uuid.uuid4().hex
        return _render_detail_response(
            request,
            service=receivable_service,
            current_user=current_user,
            order_code=resolved_order_code,
            http_status=status.HTTP_409_CONFLICT,
            error_message=exc.message,
            reversal_form_data=preserved,
        )

    redirect_url = (
        f"/finance/receivables/{resolved_order_code}?payment_reversed=1&tx={created.transaction_code}"
    )
    if created.idempotent_replay:
        redirect_url += "&replay=1"
    return RedirectResponse(url=redirect_url, status_code=status.HTTP_303_SEE_OTHER)


@router.get("/finance/payments/{transaction_code}/evidence")
def finance_payment_evidence_download(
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
