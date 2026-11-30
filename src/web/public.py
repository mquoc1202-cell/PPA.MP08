from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import EntityNotFoundError, RateLimitExceededError
from src.core.logging import get_logger
from src.core.security import apply_no_cache_headers, get_current_user_optional
from src.core.templates import templates
from src.models.public_content import PublicPageType, PublicServiceCode
from src.services.public_content_service import PublicContentService
from src.services.progress_lookup_service import (
    ProgressLookupService,
    PublicLookupFailedError,
    PublicLookupValidationError,
)
from src.services.service_request_service import (
    ServiceRequestService,
    ServiceRequestValidationError,
)

logger = get_logger("web.public")
router = APIRouter(tags=["Public Website (PUB-01)"])


def _get_public_service(db: Session = Depends(get_db)) -> PublicContentService:
    return PublicContentService(db)


def _base_context(
    request: Request,
    service: PublicContentService,
    active_nav: str,
) -> dict:
    return {
        "request": request,
        "active_nav": active_nav,
        "current_user": get_current_user_optional(request, db=service.repo.db),
        "contact_info": service.get_contact_info(),
    }


def _render_public_404(
    request: Request,
    service: PublicContentService,
    message: str,
) -> HTMLResponse:
    ctx = _base_context(request, service, active_nav="")
    ctx["error_message"] = message
    return templates.TemplateResponse(
        request=request,
        name="public/404.html",
        context=ctx,
        status_code=status.HTTP_404_NOT_FOUND,
    )


@router.get("/", response_class=HTMLResponse)
def public_home_view(
    request: Request,
    service: PublicContentService = Depends(_get_public_service),
):
    """Render Public Website Home Page (PUB-01, supersedes 007 redirect at /)."""
    ctx = _base_context(request, service, active_nav="home")
    ctx["home"] = service.get_home_context()
    return templates.TemplateResponse(request=request, name="public/home.html", context=ctx)


@router.get("/about", response_class=HTMLResponse)
def public_about_view(
    request: Request,
    service: PublicContentService = Depends(_get_public_service),
):
    """Render published Company About page (ORG-COM-001)."""
    try:
        page = service.get_published_page_by_type(PublicPageType.ABOUT)
    except EntityNotFoundError as exc:
        logger.info("Public /about unavailable: %s", exc.message)
        return _render_public_404(request, service, exc.message)
    ctx = _base_context(request, service, active_nav="about")
    ctx["page"] = page
    return templates.TemplateResponse(request=request, name="public/about.html", context=ctx)


@router.get("/services", response_class=HTMLResponse)
def public_services_list_view(
    request: Request,
    service: PublicContentService = Depends(_get_public_service),
):
    """Render published list of core services (Freight, Rental, Warehouse)."""
    ctx = _base_context(request, service, active_nav="services")
    ctx["services"] = service.list_published_services()
    return templates.TemplateResponse(request=request, name="public/services.html", context=ctx)


@router.get("/services/{slug}", response_class=HTMLResponse)
def public_service_detail_view(
    slug: str,
    request: Request,
    service: PublicContentService = Depends(_get_public_service),
):
    """Render a PUBLISHED service detail page; return 404 if DRAFT/HIDDEN/missing."""
    try:
        svc = service.get_published_service_by_slug(slug)
    except EntityNotFoundError as exc:
        logger.info("Public service slug '%s' unavailable: %s", slug, exc.message)
        return _render_public_404(request, service, exc.message)
    ctx = _base_context(request, service, active_nav="services")
    ctx["service"] = svc
    return templates.TemplateResponse(request=request, name="public/service_detail.html", context=ctx)


@router.get("/fleet", response_class=HTMLResponse)
def public_fleet_view(
    request: Request,
    service: PublicContentService = Depends(_get_public_service),
):
    """Render reference vehicle types and capacities (ORG-COM-001, no live operational data)."""
    try:
        page = service.get_published_page_by_type(PublicPageType.FLEET_REF)
    except EntityNotFoundError as exc:
        return _render_public_404(request, service, exc.message)
    ctx = _base_context(request, service, active_nav="fleet")
    ctx["page"] = page
    return templates.TemplateResponse(request=request, name="public/fleet.html", context=ctx)


@router.get("/warehouse", response_class=HTMLResponse)
def public_warehouse_view(
    request: Request,
    service: PublicContentService = Depends(_get_public_service),
):
    """Render reference transshipment warehouse info (ORG-COM-001, no live inventory)."""
    try:
        page = service.get_published_page_by_type(PublicPageType.WAREHOUSE_REF)
    except EntityNotFoundError as exc:
        return _render_public_404(request, service, exc.message)
    ctx = _base_context(request, service, active_nav="warehouse")
    ctx["page"] = page
    return templates.TemplateResponse(request=request, name="public/warehouse.html", context=ctx)


@router.get("/process", response_class=HTMLResponse)
def public_process_view(
    request: Request,
    service: PublicContentService = Depends(_get_public_service),
):
    """Render public service intake and execution workflow steps."""
    try:
        page = service.get_published_page_by_type(PublicPageType.PROCESS)
    except EntityNotFoundError as exc:
        return _render_public_404(request, service, exc.message)
    ctx = _base_context(request, service, active_nav="process")
    ctx["page"] = page
    return templates.TemplateResponse(request=request, name="public/process.html", context=ctx)


@router.get("/faq", response_class=HTMLResponse)
def public_faq_view(
    request: Request,
    service: PublicContentService = Depends(_get_public_service),
):
    """Render published FAQs or a clean empty-state page if no FAQ is published."""
    try:
        page = service.get_published_page_by_type(PublicPageType.FAQ)
    except EntityNotFoundError:
        page = None
    ctx = _base_context(request, service, active_nav="faq")
    ctx["page"] = page
    return templates.TemplateResponse(request=request, name="public/faq.html", context=ctx)


@router.get("/contact", response_class=HTMLResponse)
def public_contact_view(
    request: Request,
    service: PublicContentService = Depends(_get_public_service),
):
    """Render published company contact channels and service request entry links."""
    try:
        page = service.get_published_page_by_type(PublicPageType.CONTACT)
    except EntityNotFoundError as exc:
        return _render_public_404(request, service, exc.message)
    ctx = _base_context(request, service, active_nav="contact")
    ctx["page"] = page
    return templates.TemplateResponse(request=request, name="public/contact.html", context=ctx)


@router.get("/pages/{slug}", response_class=HTMLResponse)
def public_page_by_slug_view(
    slug: str,
    request: Request,
    service: PublicContentService = Depends(_get_public_service),
):
    """Direct slug lookup enforcing PUBLISHED gate; DRAFT/HIDDEN returns 404 (FR-003)."""
    try:
        page = service.get_published_page_by_slug(slug)
    except EntityNotFoundError as exc:
        logger.info("Blocked/missing direct public page access for slug '%s'", slug)
        return _render_public_404(request, service, exc.message)
    ctx = _base_context(request, service, active_nav="")
    ctx["page"] = page
    return templates.TemplateResponse(request=request, name="public/page.html", context=ctx)


def _get_request_service(db: Session = Depends(get_db)) -> ServiceRequestService:
    return ServiceRequestService(db)


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _default_lot_lines() -> List[Dict[str, Any]]:
    return [{"item_description": "", "counting_unit": "KIỆN", "quantity": 1}]


@router.get("/requests/new", response_class=HTMLResponse)
def public_service_request_form_view(
    request: Request,
    service_code: Optional[str] = Query(default=None, alias="service"),
    public_service: PublicContentService = Depends(_get_public_service),
    request_service: ServiceRequestService = Depends(_get_request_service),
):
    """Render PUB-02 public service request form with fresh submission_key."""
    request.session.pop("last_submitted_request_code", None)
    request.session.pop("last_submitted_lookup_token", None)

    selected = service_code.strip().upper() if service_code else ""
    if selected not in {s.value for s in PublicServiceCode}:
        selected = PublicServiceCode.FREIGHT.value

    ctx = _base_context(request, public_service, active_nav="services")
    ctx["form_data"] = {
        "service_type": selected,
        "submission_key": request_service.generate_submission_key(),
    }
    ctx["lot_lines"] = _default_lot_lines()
    ctx["field_errors"] = {}
    ctx["global_error"] = None
    return templates.TemplateResponse(request=request, name="public/request_form.html", context=ctx)


@router.post("/requests/new", response_class=HTMLResponse)
async def public_service_request_submit(
    request: Request,
    public_service: PublicContentService = Depends(_get_public_service),
    request_service: ServiceRequestService = Depends(_get_request_service),
):
    """Handle PUB-02 web form submission with validation, idempotency, and rate limiting."""
    form = await request.form()
    service_type = str(form.get("service_type") or PublicServiceCode.FREIGHT.value).strip().upper()

    lot_descs = form.getlist("lot_desc")
    lot_units = form.getlist("lot_unit")
    lot_qtys = form.getlist("lot_qty")
    lot_lines: List[Dict[str, Any]] = []
    max_len = max(len(lot_descs), len(lot_units), len(lot_qtys))
    for i in range(max_len):
        lot_lines.append({
            "item_description": str(lot_descs[i]) if i < len(lot_descs) else "",
            "counting_unit": str(lot_units[i]) if i < len(lot_units) else "",
            "quantity": str(lot_qtys[i]) if i < len(lot_qtys) else "",
        })

    if service_type == PublicServiceCode.WAREHOUSE.value:
        cargo_desc = str(form.get("wh_cargo_description") or "")
        weight_val = form.get("wh_estimated_weight_kg")
    else:
        cargo_desc = str(form.get("freight_cargo_description") or "")
        weight_val = form.get("freight_estimated_weight_kg")

    raw_payload: Dict[str, Any] = {
        "service_type": service_type,
        "customer_name": str(form.get("customer_name") or ""),
        "contact_name": str(form.get("contact_name") or ""),
        "phone": str(form.get("phone") or ""),
        "email": str(form.get("email") or ""),
        "notes": str(form.get("notes") or ""),
        "consent_accepted": form.get("consent_accepted") in {"true", "on", "1", "yes"},
        "submission_key": str(form.get("submission_key") or ""),
        "pickup_location": str(form.get("pickup_location") or ""),
        "dropoff_location": str(form.get("dropoff_location") or ""),
        "cargo_description": cargo_desc,
        "estimated_weight_kg": weight_val,
        "expected_pickup_time": str(form.get("expected_pickup_time") or ""),
        "estimated_volume": str(form.get("estimated_volume") or ""),
        "preservation_notes": str(form.get("preservation_notes") or ""),
        "desired_vehicle_type": str(form.get("desired_vehicle_type") or ""),
        "expected_start_time": str(form.get("expected_start_time") or ""),
        "expected_end_time": str(form.get("expected_end_time") or ""),
        "rental_purpose": str(form.get("rental_purpose") or ""),
        "expected_inbound_time": str(form.get("expected_inbound_time") or ""),
        "expected_outbound_time": str(form.get("expected_outbound_time") or ""),
        "lot_lines": lot_lines,
    }

    preserved_form: Dict[str, Any] = {
        key: str(val) if val is not None else ""
        for key, val in form.items()
    }
    preserved_form["consent_accepted"] = raw_payload["consent_accepted"]

    def _render_error(status_code: int, field_errors: Dict[str, str], global_error: Optional[str]) -> HTMLResponse:
        ctx = _base_context(request, public_service, active_nav="services")
        ctx["form_data"] = preserved_form
        ctx["lot_lines"] = lot_lines if lot_lines else _default_lot_lines()
        ctx["field_errors"] = field_errors
        ctx["global_error"] = global_error
        return templates.TemplateResponse(
            request=request,
            name="public/request_form.html",
            context=ctx,
            status_code=status_code,
        )

    try:
        receipt = request_service.submit_public_request(
            raw_payload,
            client_ip=_extract_client_ip(request),
        )
    except ServiceRequestValidationError as exc:
        return _render_error(status.HTTP_400_BAD_REQUEST, exc.field_errors, None)
    except RateLimitExceededError as exc:
        return _render_error(status.HTTP_429_TOO_MANY_REQUESTS, {}, exc.message)

    prev_code = request.session.get("last_submitted_request_code")
    if receipt.lookup_token:
        request.session["last_submitted_lookup_token"] = receipt.lookup_token
    elif prev_code != receipt.request_code:
        request.session.pop("last_submitted_lookup_token", None)
    request.session["last_submitted_request_code"] = receipt.request_code
    return RedirectResponse(url="/requests/confirmation", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/requests/confirmation", response_class=HTMLResponse)
def public_service_request_confirmation_view(
    request: Request,
    public_service: PublicContentService = Depends(_get_public_service),
    request_service: ServiceRequestService = Depends(_get_request_service),
):
    """Render session-scoped confirmation receipt without exposing request_code or token in URL."""
    request_code = request.session.get("last_submitted_request_code")
    if not request_code:
        return RedirectResponse(url="/requests/new", status_code=status.HTTP_303_SEE_OTHER)
    try:
        receipt = request_service.get_receipt_by_code(request_code)
    except EntityNotFoundError:
        request.session.pop("last_submitted_request_code", None)
        request.session.pop("last_submitted_lookup_token", None)
        return RedirectResponse(url="/requests/new", status_code=status.HTTP_303_SEE_OTHER)

    session_token = request.session.get("last_submitted_lookup_token")
    if session_token:
        receipt.lookup_token = session_token
        receipt.lookup_token_notice = (
            "Vui lòng lưu giữ riêng mã yêu cầu và token tra cứu này để theo dõi tiến độ về sau. "
            "Hệ thống chỉ lưu bản băm bảo mật, không tự ghi token vào URL và không gửi lại tự động."
        )

    ctx = _base_context(request, public_service, active_nav="services")
    ctx["receipt"] = receipt
    response = templates.TemplateResponse(request=request, name="public/request_receipt.html", context=ctx)
    apply_no_cache_headers(response)
    return response


def _get_lookup_service(db: Session = Depends(get_db)) -> ProgressLookupService:
    return ProgressLookupService(db)


@router.get("/lookup", response_class=HTMLResponse)
def public_progress_lookup_form_view(
    request: Request,
    public_service: PublicContentService = Depends(_get_public_service),
):
    """Render PUB-04 public progress lookup form without any prefilled token in URL."""
    ctx = _base_context(request, public_service, active_nav="lookup")
    ctx["lookup_code_value"] = ""
    ctx["progress"] = None
    ctx["error_message"] = None
    ctx["rate_limited_message"] = None
    response = templates.TemplateResponse(request=request, name="public/lookup.html", context=ctx)
    apply_no_cache_headers(response)
    return response


@router.post("/lookup", response_class=HTMLResponse)
async def public_progress_lookup_submit(
    request: Request,
    public_service: PublicContentService = Depends(_get_public_service),
    lookup_service: ProgressLookupService = Depends(_get_lookup_service),
):
    """Handle PUB-04 POST lookup submission with NFR-03/BR-18/NFR-12 guarantees."""
    form = await request.form()
    raw_code = str(form.get("lookup_code") or "")
    raw_token = str(form.get("lookup_token") or "")
    client_ip = _extract_client_ip(request)

    ctx = _base_context(request, public_service, active_nav="lookup")
    ctx["lookup_code_value"] = raw_code.strip()
    ctx["progress"] = None
    ctx["error_message"] = None
    ctx["rate_limited_message"] = None
    status_code = status.HTTP_200_OK

    try:
        view, _matched_by = lookup_service.lookup_progress(
            lookup_code=raw_code,
            lookup_token=raw_token,
            client_ip=client_ip,
        )
        ctx["progress"] = view
        ctx["lookup_code_value"] = view.order_code or view.request_code
    except RateLimitExceededError as exc:
        ctx["rate_limited_message"] = exc.message
        status_code = status.HTTP_429_TOO_MANY_REQUESTS
    except PublicLookupValidationError as exc:
        ctx["error_message"] = exc.message
        status_code = status.HTTP_400_BAD_REQUEST
    except PublicLookupFailedError as exc:
        ctx["error_message"] = exc.message
        status_code = status.HTTP_404_NOT_FOUND

    response = templates.TemplateResponse(
        request=request,
        name="public/lookup.html",
        context=ctx,
        status_code=status_code,
    )
    apply_no_cache_headers(response)
    return response
