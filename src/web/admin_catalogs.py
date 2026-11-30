from typing import Optional
from fastapi import APIRouter, Depends, Form, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import BusinessRuleViolationError, ConflictError, EntityNotFoundError
from src.core.security import apply_no_cache_headers, require_role
from src.core.templates import templates
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.shared_catalog import (
    EDITABLE_CATALOG_CATEGORIES,
    VALID_CATALOG_CATEGORIES,
    CatalogItemCreateRequest,
    CatalogItemStatusRequest,
    CatalogItemUpdateRequest,
    FacilityConfigUpdateRequest,
)
from src.services.shared_catalog_service import SharedCatalogService

router = APIRouter(prefix="/admin/catalogs", tags=["Admin Shared Catalogs Web (ADM-03)"])


def _get_service(db: Session = Depends(get_db)) -> SharedCatalogService:
    return SharedCatalogService(db)


def _render_catalog_page(
    request: Request,
    service: SharedCatalogService,
    current_user: UserSession,
    *,
    category: Optional[str] = None,
    status_filter: Optional[str] = None,
    success_message: Optional[str] = None,
    error_message: Optional[str] = None,
    form_data: Optional[dict] = None,
    http_status: int = status.HTTP_200_OK,
):
    items = service.list_items(category=category, status=status_filter)
    facility = service.get_facility_config()
    audit_logs = service.list_audit_logs(limit=25)
    resp = templates.TemplateResponse(
        request=request,
        name="admin/catalogs/index.html",
        context={
            "active_tab": "admin_catalogs",
            "current_user": current_user,
            "items": items,
            "facility": facility,
            "audit_logs": audit_logs,
            "selected_category": category or "",
            "selected_status": status_filter or "",
            "valid_categories": VALID_CATALOG_CATEGORIES,
            "editable_categories": EDITABLE_CATALOG_CATEGORIES,
            "success_message": success_message,
            "error_message": error_message,
            "form_data": form_data or {"category": "VEHICLE_TYPE", "code": "", "name": "", "description": ""},
        },
        status_code=http_status,
    )
    apply_no_cache_headers(resp)
    return resp


@router.get("", response_class=HTMLResponse)
def admin_catalogs_index(
    request: Request,
    category: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    success: Optional[str] = Query(None),
    service: SharedCatalogService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    return _render_catalog_page(
        request,
        service,
        current_user,
        category=category,
        status_filter=status_filter,
        success_message=success,
    )


@router.post("/create", response_class=HTMLResponse)
def admin_catalogs_create(
    request: Request,
    category: str = Form("VEHICLE_TYPE"),
    code: str = Form(""),
    name: str = Form(""),
    description: str = Form(""),
    service: SharedCatalogService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    form_data = {"category": category, "code": code, "name": name, "description": description}
    try:
        req = CatalogItemCreateRequest(category=category, code=code, name=name, description=description)
        service.create_item(req, actor_user_id=current_user.id)
        return RedirectResponse(
            url="/admin/catalogs?success=Đã+thêm+mục+danh+mục+mới",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except ValidationError as exc:
        err_msg = "; ".join(e.get("msg", "Dữ liệu không hợp lệ") for e in exc.errors())
        http_status = status.HTTP_400_BAD_REQUEST
    except ConflictError as exc:
        err_msg = exc.message
        http_status = status.HTTP_409_CONFLICT
    except BusinessRuleViolationError as exc:
        err_msg = exc.message
        http_status = status.HTTP_400_BAD_REQUEST

    return _render_catalog_page(
        request,
        service,
        current_user,
        error_message=err_msg,
        form_data=form_data,
        http_status=http_status,
    )


@router.post("/{item_id}/edit", response_class=HTMLResponse)
def admin_catalogs_edit(
    request: Request,
    item_id: int,
    name: str = Form(""),
    description: str = Form(""),
    expected_updated_at: Optional[str] = Form(None),
    service: SharedCatalogService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    try:
        req = CatalogItemUpdateRequest(
            name=name,
            description=description,
            expected_updated_at=expected_updated_at,
        )
        service.update_item(item_id, req, actor_user_id=current_user.id)
        return RedirectResponse(
            url="/admin/catalogs?success=Đã+cập+nhật+danh+mục",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except ValidationError as exc:
        err_msg = "; ".join(e.get("msg", "Dữ liệu không hợp lệ") for e in exc.errors())
        http_status = status.HTTP_400_BAD_REQUEST
    except ConflictError as exc:
        err_msg = exc.message
        http_status = status.HTTP_409_CONFLICT
    except (BusinessRuleViolationError, EntityNotFoundError) as exc:
        err_msg = exc.message
        http_status = status.HTTP_400_BAD_REQUEST

    return _render_catalog_page(request, service, current_user, error_message=err_msg, http_status=http_status)


@router.post("/{item_id}/status", response_class=HTMLResponse)
def admin_catalogs_status(
    request: Request,
    item_id: int,
    new_status: str = Form(..., alias="status"),
    reason: str = Form(""),
    expected_updated_at: Optional[str] = Form(None),
    service: SharedCatalogService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    try:
        req = CatalogItemStatusRequest(
            status=new_status,
            reason=reason,
            expected_updated_at=expected_updated_at,
        )
        service.change_status(item_id, req, actor_user_id=current_user.id)
        return RedirectResponse(
            url="/admin/catalogs?success=Đã+cập+nhật+trạng+thái+danh+mục",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except ValidationError as exc:
        err_msg = "; ".join(e.get("msg", "Dữ liệu không hợp lệ") for e in exc.errors())
        http_status = status.HTTP_400_BAD_REQUEST
    except ConflictError as exc:
        err_msg = exc.message
        http_status = status.HTTP_409_CONFLICT
    except (BusinessRuleViolationError, EntityNotFoundError) as exc:
        err_msg = exc.message
        http_status = status.HTTP_400_BAD_REQUEST

    return _render_catalog_page(request, service, current_user, error_message=err_msg, http_status=http_status)


@router.post("/facility", response_class=HTMLResponse)
def admin_catalogs_facility_update(
    request: Request,
    facility_name: str = Form(""),
    address: str = Form(""),
    contact_phone: str = Form(""),
    contact_email: str = Form(""),
    notes: str = Form(""),
    service: SharedCatalogService = Depends(_get_service),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    try:
        req = FacilityConfigUpdateRequest(
            facility_name=facility_name,
            address=address,
            contact_phone=contact_phone,
            contact_email=contact_email,
            notes=notes,
        )
        service.update_facility_config(req, actor_user_id=current_user.id)
        return RedirectResponse(
            url="/admin/catalogs?success=Đã+cập+nhật+thông+tin+kho+%26+liên+hệ",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except ValidationError as exc:
        err_msg = "; ".join(e.get("msg", "Dữ liệu không hợp lệ") for e in exc.errors())
        http_status = status.HTTP_400_BAD_REQUEST
    except BusinessRuleViolationError as exc:
        err_msg = exc.message
        http_status = status.HTTP_400_BAD_REQUEST

    return _render_catalog_page(request, service, current_user, error_message=err_msg, http_status=http_status)
