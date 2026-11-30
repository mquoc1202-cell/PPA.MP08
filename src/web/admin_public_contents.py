import math
from typing import Optional
from fastapi import APIRouter, Depends, Form, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.core.security import apply_no_cache_headers, require_role
from src.core.templates import templates
from src.models.public_content import PublicPageType, PublicServiceCode, PublishStatus
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.cms_content import CmsContentCreateRequest, CmsContentUpdateRequest
from src.services.cms_content_service import CmsContentService
from src.services.public_content_service import PublicContentService

router = APIRouter(prefix="/admin/public-contents", tags=["CMS Public Contents Web (PUB-05)"])

_PAGE_TYPES = [pt.value for pt in PublicPageType]
_STATUSES = [st.value for st in PublishStatus]
_SERVICE_CODES = [sc.value for sc in PublicServiceCode]


def _get_cms_service(db: Session = Depends(get_db)) -> CmsContentService:
    return CmsContentService(db)


def _get_public_service(db: Session = Depends(get_db)) -> PublicContentService:
    return PublicContentService(db)


@router.get("", response_class=HTMLResponse)
def admin_cms_list_view(
    request: Request,
    page_type: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
    service: CmsContentService = Depends(_get_cms_service),
):
    page_size = 15
    items, total = service.list_contents(
        page_type=page_type,
        status=status_filter,
        search=search,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total else 1
    success_message = request.query_params.get("success_msg")
    response = templates.TemplateResponse(
        request=request,
        name="admin/public_contents/list.html",
        context={
            "active_tab": "cms",
            "current_user": current_user,
            "items": items,
            "total_items": total,
            "page": page,
            "total_pages": total_pages,
            "filter_page_type": page_type or "",
            "filter_status": status_filter or "",
            "filter_search": search or "",
            "page_types": _PAGE_TYPES,
            "statuses": _STATUSES,
            "success_message": success_message,
            "error_message": None,
        },
    )
    apply_no_cache_headers(response)
    return response


@router.get("/create", response_class=HTMLResponse)
def admin_cms_create_form(
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
):
    response = templates.TemplateResponse(
        request=request,
        name="admin/public_contents/form.html",
        context={
            "active_tab": "cms",
            "current_user": current_user,
            "form_data": {"status": PublishStatus.DRAFT.value, "page_type": PublicPageType.CUSTOM.value, "sort_order": 0},
            "page_types": _PAGE_TYPES,
            "service_codes": _SERVICE_CODES,
            "statuses": _STATUSES,
            "error_message": None,
        },
    )
    apply_no_cache_headers(response)
    return response


@router.post("/create", response_class=HTMLResponse)
async def admin_cms_create_submit(
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
    service: CmsContentService = Depends(_get_cms_service),
):
    form = await request.form()
    form_data = {k: str(v) for k, v in form.items()}
    try:
        payload = CmsContentCreateRequest(
            slug=form_data.get("slug", ""),
            page_type=form_data.get("page_type", "CUSTOM"),
            service_code=form_data.get("service_code") or None,
            title=form_data.get("title", ""),
            summary=form_data.get("summary") or None,
            body_html=form_data.get("body_html", ""),
            reference_price_note=form_data.get("reference_price_note") or None,
            metadata_json=form_data.get("metadata_json") or None,
            status=form_data.get("status", "DRAFT"),
            sort_order=int(form_data.get("sort_order") or 0),
            contact_hotline=form_data.get("contact_hotline") or None,
            contact_email=form_data.get("contact_email") or None,
            contact_address=form_data.get("contact_address") or None,
            contact_working_hours=form_data.get("contact_working_hours") or None,
        )
        detail = service.create_content(
            payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
        )
        return RedirectResponse(
            url=f"/admin/public-contents/{detail.id}?success=1",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except (ValueError, BusinessRuleViolationError) as exc:
        err_msg = exc.message if isinstance(exc, BusinessRuleViolationError) else str(exc)
        response = templates.TemplateResponse(
            request=request,
            name="admin/public_contents/form.html",
            context={
                "active_tab": "cms",
                "current_user": current_user,
                "form_data": form_data,
                "page_types": _PAGE_TYPES,
                "service_codes": _SERVICE_CODES,
                "statuses": _STATUSES,
                "error_message": err_msg,
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
        apply_no_cache_headers(response)
        return response


@router.get("/{content_id}", response_class=HTMLResponse)
def admin_cms_detail_view(
    content_id: int,
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
    service: CmsContentService = Depends(_get_cms_service),
):
    detail = service.get_content_detail(content_id)
    success_msg = "Đã lưu nội dung và cập nhật lịch sử thành công." if request.query_params.get("success") else None
    response = templates.TemplateResponse(
        request=request,
        name="admin/public_contents/detail.html",
        context={
            "active_tab": "cms",
            "current_user": current_user,
            "detail": detail,
            "form_data": {},
            "page_types": _PAGE_TYPES,
            "service_codes": _SERVICE_CODES,
            "statuses": _STATUSES,
            "success_message": success_msg,
            "error_message": None,
        },
    )
    apply_no_cache_headers(response)
    return response


@router.post("/{content_id}/edit", response_class=HTMLResponse)
async def admin_cms_edit_submit(
    content_id: int,
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
    service: CmsContentService = Depends(_get_cms_service),
):
    form = await request.form()
    form_data = {k: str(v) for k, v in form.items()}
    try:
        payload = CmsContentUpdateRequest(
            slug=form_data.get("slug", ""),
            page_type=form_data.get("page_type", ""),
            service_code=form_data.get("service_code") or None,
            title=form_data.get("title", ""),
            summary=form_data.get("summary") or None,
            body_html=form_data.get("body_html", ""),
            reference_price_note=form_data.get("reference_price_note") or None,
            metadata_json=form_data.get("metadata_json") if "metadata_json" in form_data else None,
            status=form_data.get("status", "DRAFT"),
            sort_order=int(form_data.get("sort_order") or 0),
            change_summary=form_data.get("change_summary") or None,
            contact_hotline=form_data.get("contact_hotline") if "contact_hotline" in form_data else None,
            contact_email=form_data.get("contact_email") if "contact_email" in form_data else None,
            contact_address=form_data.get("contact_address") if "contact_address" in form_data else None,
            contact_working_hours=form_data.get("contact_working_hours") if "contact_working_hours" in form_data else None,
        )
        service.update_content(
            content_id,
            payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
        )
        return RedirectResponse(
            url=f"/admin/public-contents/{content_id}?success=1",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except (ValueError, BusinessRuleViolationError) as exc:
        detail = service.get_content_detail(content_id)
        err_msg = exc.message if isinstance(exc, BusinessRuleViolationError) else str(exc)
        response = templates.TemplateResponse(
            request=request,
            name="admin/public_contents/detail.html",
            context={
                "active_tab": "cms",
                "current_user": current_user,
                "detail": detail,
                "form_data": form_data,
                "page_types": _PAGE_TYPES,
                "service_codes": _SERVICE_CODES,
                "statuses": _STATUSES,
                "success_message": None,
                "error_message": err_msg,
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
        apply_no_cache_headers(response)
        return response


@router.post("/{content_id}/status", response_class=HTMLResponse)
def admin_cms_status_submit(
    content_id: int,
    request: Request,
    new_status: str = Form(..., alias="status"),
    reason: Optional[str] = Form(default=None),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
    service: CmsContentService = Depends(_get_cms_service),
):
    try:
        service.change_status(
            content_id,
            new_status,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            reason=reason,
        )
        return RedirectResponse(
            url=f"/admin/public-contents/{content_id}?success=1",
            status_code=status.HTTP_303_SEE_OTHER,
        )
    except BusinessRuleViolationError as exc:
        detail = service.get_content_detail(content_id)
        response = templates.TemplateResponse(
            request=request,
            name="admin/public_contents/detail.html",
            context={
                "active_tab": "cms",
                "current_user": current_user,
                "detail": detail,
                "form_data": {},
                "page_types": _PAGE_TYPES,
                "service_codes": _SERVICE_CODES,
                "statuses": _STATUSES,
                "success_message": None,
                "error_message": exc.message,
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
        apply_no_cache_headers(response)
        return response


@router.get("/{content_id}/preview", response_class=HTMLResponse)
def admin_cms_preview_view(
    content_id: int,
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
    cms_service: CmsContentService = Depends(_get_cms_service),
    public_service: PublicContentService = Depends(_get_public_service),
):
    preview = cms_service.get_preview(content_id)
    response = templates.TemplateResponse(
        request=request,
        name="public/content_preview.html",
        context={
            "request": request,
            "active_nav": "home",
            "current_user": current_user,
            "contact_info": public_service.get_contact_info(),
            "preview": preview,
        },
    )
    apply_no_cache_headers(response)
    return response
