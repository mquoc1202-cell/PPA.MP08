from typing import Dict, Optional
from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.core.security import apply_no_cache_headers, require_role
from src.core.templates import templates
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.order_cancellation import (
    OrderCancellationConfirmRequest,
    OrderCancellationProposalRequest,
    OrderCancellationRejectRequest,
)
from src.services.customer_service import ConcurrencyConflictError
from src.services.order_cancellation_service import OrderCancellationService
from src.services.service_order_service import ServiceOrderService

router = APIRouter(tags=["Pre-Execution Order Cancellation Web (SAL-09)"])


def _get_cancellation_service(db: Session = Depends(get_db)) -> OrderCancellationService:
    return OrderCancellationService(db)


def _render_detail_error(
    request: Request,
    db: Session,
    *,
    order_code: str,
    current_user: UserSession,
    error_message: str,
    http_status: int,
    proposal_form_data: Optional[Dict[str, str]] = None,
    confirm_form_data: Optional[Dict[str, str]] = None,
) -> HTMLResponse:
    try:
        detail = ServiceOrderService(db).get_order_detail(order_code, actor_role=current_user.role)
    except EntityNotFoundError as exc:
        resp = templates.TemplateResponse(
            request=request,
            name="error/404.html",
            context={"current_user": current_user, "error": exc.message},
            status_code=status.HTTP_404_NOT_FOUND,
        )
        apply_no_cache_headers(resp)
        return resp

    resp = templates.TemplateResponse(
        request=request,
        name="sales/orders/detail.html",
        context={
            "active_tab": "sales_orders",
            "current_user": current_user,
            "detail": detail,
            "contact_form_data": {},
            "surcharge_form_data": {},
            "cancel_proposal_form_data": proposal_form_data or {},
            "cancel_confirm_form_data": confirm_form_data or {},
            "success_message": None,
            "error_message": error_message,
        },
        status_code=http_status,
    )
    apply_no_cache_headers(resp)
    return resp


@router.post("/sales/orders/{order_code}/cancel-requests", response_class=HTMLResponse)
def sales_orders_propose_cancellation_submit(
    request: Request,
    order_code: str,
    reason: str = Form(""),
    impact_summary: Optional[str] = Form(default=None),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: OrderCancellationService = Depends(_get_cancellation_service),
    db: Session = Depends(get_db),
):
    code_norm = order_code.strip().upper()
    preserved = {
        "reason": reason,
        "impact_summary": impact_summary or "",
    }
    try:
        validated = OrderCancellationProposalRequest(
            reason=reason,
            impact_summary=impact_summary,
        )
        item = service.propose_cancellation(
            code_norm,
            reason=validated.reason,
            impact_summary=validated.impact_summary,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except ValidationError as exc:
        first_err = exc.errors()[0].get("msg", "Dữ liệu đề xuất hủy đơn chưa hợp lệ.")
        return _render_detail_error(
            request,
            db,
            order_code=code_norm,
            current_user=current_user,
            error_message=first_err,
            http_status=status.HTTP_400_BAD_REQUEST,
            proposal_form_data=preserved,
        )
    except EntityNotFoundError as exc:
        return _render_detail_error(
            request,
            db,
            order_code=code_norm,
            current_user=current_user,
            error_message=exc.message,
            http_status=status.HTTP_404_NOT_FOUND,
            proposal_form_data=preserved,
        )
    except BusinessRuleViolationError as exc:
        return _render_detail_error(
            request,
            db,
            order_code=code_norm,
            current_user=current_user,
            error_message=exc.message,
            http_status=status.HTTP_400_BAD_REQUEST,
            proposal_form_data=preserved,
        )

    return RedirectResponse(
        url=f"/sales/orders/{code_norm}?cancel_proposed={item.cancellation_code}",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/sales/orders/{order_code}/cancel", response_class=HTMLResponse)
def sales_orders_cancel_submit(
    request: Request,
    order_code: str,
    reason: str = Form(""),
    version: int = Form(...),
    current_user: UserSession = Depends(require_role([UserRole.MGR.value])),
    service: OrderCancellationService = Depends(_get_cancellation_service),
    db: Session = Depends(get_db),
):
    code_norm = order_code.strip().upper()
    preserved = {"reason": reason}
    try:
        validated = OrderCancellationConfirmRequest(reason=reason, version=version)
        service.cancel_order(
            code_norm,
            reason=validated.reason,
            version=validated.version,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except ValidationError as exc:
        first_err = exc.errors()[0].get("msg", "Lý do hủy đơn chưa hợp lệ (NFR-12).")
        return _render_detail_error(
            request,
            db,
            order_code=code_norm,
            current_user=current_user,
            error_message=first_err,
            http_status=status.HTTP_400_BAD_REQUEST,
            confirm_form_data=preserved,
        )
    except ConcurrencyConflictError as exc:
        return _render_detail_error(
            request,
            db,
            order_code=code_norm,
            current_user=current_user,
            error_message=exc.message,
            http_status=status.HTTP_409_CONFLICT,
            confirm_form_data=preserved,
        )
    except EntityNotFoundError as exc:
        return _render_detail_error(
            request,
            db,
            order_code=code_norm,
            current_user=current_user,
            error_message=exc.message,
            http_status=status.HTTP_404_NOT_FOUND,
            confirm_form_data=preserved,
        )
    except BusinessRuleViolationError as exc:
        return _render_detail_error(
            request,
            db,
            order_code=code_norm,
            current_user=current_user,
            error_message=exc.message,
            http_status=status.HTTP_400_BAD_REQUEST,
            confirm_form_data=preserved,
        )

    return RedirectResponse(
        url=f"/sales/orders/{code_norm}?cancelled=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/sales/cancellations/{cancellation_code}/reject", response_class=HTMLResponse)
def sales_cancellations_reject_submit(
    request: Request,
    cancellation_code: str,
    review_notes: str = Form(""),
    version: int = Form(...),
    current_user: UserSession = Depends(require_role([UserRole.MGR.value])),
    service: OrderCancellationService = Depends(_get_cancellation_service),
    db: Session = Depends(get_db),
):
    code_norm = cancellation_code.strip().upper()
    existing = service.cancel_repo.get_by_code(code_norm)
    order_code = existing.service_order.order_code if existing and existing.service_order else ""
    try:
        validated = OrderCancellationRejectRequest(review_notes=review_notes, version=version)
        item = service.reject_cancellation_request(
            code_norm,
            review_notes=validated.review_notes,
            version=validated.version,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except ValidationError as exc:
        first_err = exc.errors()[0].get("msg", "Ghi chú từ chối đề xuất hủy đơn chưa hợp lệ.")
        if order_code:
            return _render_detail_error(
                request,
                db,
                order_code=order_code,
                current_user=current_user,
                error_message=first_err,
                http_status=status.HTTP_400_BAD_REQUEST,
            )
        raise BusinessRuleViolationError(first_err)
    except ConcurrencyConflictError as exc:
        if order_code:
            return _render_detail_error(
                request,
                db,
                order_code=order_code,
                current_user=current_user,
                error_message=exc.message,
                http_status=status.HTTP_409_CONFLICT,
            )
        raise
    except EntityNotFoundError as exc:
        resp = templates.TemplateResponse(
            request=request,
            name="error/404.html",
            context={"current_user": current_user, "error": exc.message},
            status_code=status.HTTP_404_NOT_FOUND,
        )
        apply_no_cache_headers(resp)
        return resp
    except BusinessRuleViolationError as exc:
        if order_code:
            return _render_detail_error(
                request,
                db,
                order_code=order_code,
                current_user=current_user,
                error_message=exc.message,
                http_status=status.HTTP_400_BAD_REQUEST,
            )
        raise

    return RedirectResponse(
        url=f"/sales/orders/{item.order_code}?cancel_rejected={item.cancellation_code}",
        status_code=status.HTTP_303_SEE_OTHER,
    )

