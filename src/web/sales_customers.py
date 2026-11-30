import math
from typing import Optional
from fastapi import APIRouter, Depends, Form, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import BusinessRuleViolationError
from src.core.security import apply_no_cache_headers, require_role
from src.core.templates import templates
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.customer import CustomerCreateRequest, CustomerUpdateRequest
from src.services.customer_service import (
    ConcurrencyConflictError,
    CustomerService,
    DuplicateCustomerDetectedError,
)

router = APIRouter(prefix="/sales/customers", tags=["Sales Customers Web (SAL-01)"])


def _get_customer_service(db: Session = Depends(get_db)) -> CustomerService:
    return CustomerService(db)


@router.get("", response_class=HTMLResponse)
def sales_customers_list_view(
    request: Request,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    customer_type: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.MGR.value])),
    service: CustomerService = Depends(_get_customer_service),
):
    page_size = 15
    items, total = service.list_customers(
        status=status_filter,
        customer_type=customer_type,
        search=search,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total else 1
    response = templates.TemplateResponse(
        request=request,
        name="sales/customers/list.html",
        context={
            "active_tab": "sales_customers",
            "current_user": current_user,
            "items": items,
            "total_items": total,
            "page": page,
            "total_pages": total_pages,
            "filter_status": status_filter or "",
            "filter_customer_type": customer_type or "",
            "filter_search": search or "",
        },
    )
    apply_no_cache_headers(response)
    return response


@router.get("/create", response_class=HTMLResponse)
def sales_customers_create_form(
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
):
    response = templates.TemplateResponse(
        request=request,
        name="sales/customers/form.html",
        context={
            "active_tab": "sales_customers",
            "current_user": current_user,
            "form_data": {"customer_type": "BUSINESS"},
            "duplicate_candidates": [],
            "error_message": None,
        },
    )
    apply_no_cache_headers(response)
    return response


@router.post("/create", response_class=HTMLResponse)
async def sales_customers_create_submit(
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: CustomerService = Depends(_get_customer_service),
):
    form = await request.form()
    form_data = {k: str(v) for k, v in form.items()}
    confirm_override = form.get("confirm_separate_creation") in {"true", "on", "1", "yes"}
    form_data["confirm_separate_creation"] = confirm_override

    try:
        payload = CustomerCreateRequest(
            customer_type=form_data.get("customer_type", "BUSINESS"),
            name=form_data.get("name", ""),
            contact_name=form_data.get("contact_name", ""),
            phone=form_data.get("phone", ""),
            email=form_data.get("email") or None,
            address=form_data.get("address") or None,
            notes=form_data.get("notes") or None,
            confirm_separate_creation=confirm_override,
            separate_creation_reason=form_data.get("separate_creation_reason") or None,
        )
        detail = service.create_customer(
            payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
        )
        return RedirectResponse(
            url=f"/sales/customers/{detail.id}?success=1",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except DuplicateCustomerDetectedError as exc:
        response = templates.TemplateResponse(
            request=request,
            name="sales/customers/form.html",
            context={
                "active_tab": "sales_customers",
                "current_user": current_user,
                "form_data": form_data,
                "duplicate_candidates": exc.duplicate_candidates,
                "error_message": exc.message,
            },
            status_code=status.HTTP_409_CONFLICT,
        )
        apply_no_cache_headers(response)
        return response
    except (ValueError, BusinessRuleViolationError) as exc:
        err_msg = exc.message if isinstance(exc, BusinessRuleViolationError) else str(exc)
        response = templates.TemplateResponse(
            request=request,
            name="sales/customers/form.html",
            context={
                "active_tab": "sales_customers",
                "current_user": current_user,
                "form_data": form_data,
                "duplicate_candidates": [],
                "error_message": err_msg,
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
        apply_no_cache_headers(response)
        return response


@router.get("/{customer_id}", response_class=HTMLResponse)
def sales_customers_detail_view(
    customer_id: int,
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.MGR.value])),
    service: CustomerService = Depends(_get_customer_service),
):
    detail = service.get_customer_detail(customer_id)
    success_msg = "Đã lưu hồ sơ khách hàng thành công." if request.query_params.get("success") else None
    response = templates.TemplateResponse(
        request=request,
        name="sales/customers/detail.html",
        context={
            "active_tab": "sales_customers",
            "current_user": current_user,
            "detail": detail,
            "form_data": {},
            "duplicate_candidates": [],
            "success_message": success_msg,
            "error_message": None,
        },
    )
    apply_no_cache_headers(response)
    return response


@router.post("/{customer_id}/edit", response_class=HTMLResponse)
async def sales_customers_edit_submit(
    customer_id: int,
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: CustomerService = Depends(_get_customer_service),
):
    form = await request.form()
    form_data = {k: str(v) for k, v in form.items()}
    confirm_override = form.get("confirm_separate_creation") in {"true", "on", "1", "yes"}
    form_data["confirm_separate_creation"] = confirm_override

    try:
        payload = CustomerUpdateRequest(
            customer_type=form_data.get("customer_type", "BUSINESS"),
            name=form_data.get("name", ""),
            contact_name=form_data.get("contact_name", ""),
            phone=form_data.get("phone", ""),
            email=form_data.get("email") or None,
            address=form_data.get("address") or None,
            notes=form_data.get("notes") or None,
            confirm_separate_creation=confirm_override,
            separate_creation_reason=form_data.get("separate_creation_reason") or None,
            version=int(form_data.get("version") or 1),
        )
        service.update_customer(
            customer_id,
            payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
        )
        return RedirectResponse(
            url=f"/sales/customers/{customer_id}?success=1",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except DuplicateCustomerDetectedError as exc:
        detail = service.get_customer_detail(customer_id)
        response = templates.TemplateResponse(
            request=request,
            name="sales/customers/detail.html",
            context={
                "active_tab": "sales_customers",
                "current_user": current_user,
                "detail": detail,
                "form_data": form_data,
                "duplicate_candidates": exc.duplicate_candidates,
                "success_message": None,
                "error_message": exc.message,
            },
            status_code=status.HTTP_409_CONFLICT,
        )
        apply_no_cache_headers(response)
        return response
    except ConcurrencyConflictError as exc:
        detail = service.get_customer_detail(customer_id)
        response = templates.TemplateResponse(
            request=request,
            name="sales/customers/detail.html",
            context={
                "active_tab": "sales_customers",
                "current_user": current_user,
                "detail": detail,
                "form_data": {},
                "duplicate_candidates": [],
                "success_message": None,
                "error_message": exc.message,
            },
            status_code=status.HTTP_409_CONFLICT,
        )
        apply_no_cache_headers(response)
        return response
    except (ValueError, BusinessRuleViolationError) as exc:
        detail = service.get_customer_detail(customer_id)
        err_msg = exc.message if isinstance(exc, BusinessRuleViolationError) else str(exc)
        response = templates.TemplateResponse(
            request=request,
            name="sales/customers/detail.html",
            context={
                "active_tab": "sales_customers",
                "current_user": current_user,
                "detail": detail,
                "form_data": form_data,
                "duplicate_candidates": [],
                "success_message": None,
                "error_message": err_msg,
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
        apply_no_cache_headers(response)
        return response


@router.post("/{customer_id}/status", response_class=HTMLResponse)
def sales_customers_status_submit(
    customer_id: int,
    request: Request,
    new_status: str = Form(..., alias="status"),
    reason: str = Form(default=""),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: CustomerService = Depends(_get_customer_service),
):
    try:
        service.change_status(
            customer_id,
            new_status,
            reason,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
        )
        return RedirectResponse(
            url=f"/sales/customers/{customer_id}?success=1",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except BusinessRuleViolationError as exc:
        detail = service.get_customer_detail(customer_id)
        response = templates.TemplateResponse(
            request=request,
            name="sales/customers/detail.html",
            context={
                "active_tab": "sales_customers",
                "current_user": current_user,
                "detail": detail,
                "form_data": {},
                "duplicate_candidates": [],
                "success_message": None,
                "error_message": exc.message,
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
        apply_no_cache_headers(response)
        return response
