import math
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, Form, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.core.logging import get_logger
from src.core.security import apply_no_cache_headers, require_role
from src.core.templates import templates
from src.models.public_content import PublicServiceCode
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.sales_request import InternalServiceRequestCreate
from src.services.customer_service import ConcurrencyConflictError, CustomerService
from src.services.sales_assignment_service import SalesAssignmentService
from src.services.sales_intake_service import ServiceRequestIntakeService
from src.services.service_request_service import (
    ServiceRequestService,
    ServiceRequestValidationError,
)

logger = get_logger("web_sales_intake")

router = APIRouter(prefix="/sales/requests", tags=["Sales Requests Intake Web (SAL-02)"])

SESSION_TOKEN_FLASH_KEY = "sal02_once_lookup_token"


def _get_intake_service(db: Session = Depends(get_db)) -> ServiceRequestIntakeService:
    return ServiceRequestIntakeService(db)


def _get_customer_service(db: Session = Depends(get_db)) -> CustomerService:
    return CustomerService(db)


def _get_assignment_service(db: Session = Depends(get_db)) -> SalesAssignmentService:
    return SalesAssignmentService(db)


def _default_lot_lines() -> List[Dict[str, Any]]:
    return [{"item_description": "", "counting_unit": "KIỆN", "quantity": 1}]


def _pop_once_token(request: Request, request_code: str) -> Optional[str]:
    payload = request.session.get(SESSION_TOKEN_FLASH_KEY)
    if isinstance(payload, dict) and payload.get("code") == request_code:
        request.session.pop(SESSION_TOKEN_FLASH_KEY, None)
        token = payload.get("token")
        return str(token) if token else None
    return None


def _render_detail(
    request: Request,
    *,
    intake_service: ServiceRequestIntakeService,
    customer_service: CustomerService,
    current_user: UserSession,
    request_code: str,
    assignment_service: Optional[SalesAssignmentService] = None,
    once_lookup_token: Optional[str] = None,
    comm_form_data: Optional[Dict[str, Any]] = None,
    success_message: Optional[str] = None,
    error_message: Optional[str] = None,
    status_code: int = status.HTTP_200_OK,
) -> HTMLResponse:
    detail = intake_service.get_request_detail(request_code)
    active_customers, _ = customer_service.list_customers(status="ACTIVE", page=1, page_size=100)
    assign_svc = assignment_service or SalesAssignmentService(intake_service.db)
    active_sal_assignees = assign_svc.list_active_sal_assignees()
    from src.services.sri01_normalization_service import SRI01NormalizationService
    from src.services.sri02_duplicate_service import SRI02DuplicateService
    from src.services.sri03_classification_service import SRI03ClassificationService
    from src.services.sri04_extraction_service import SRI04ExtractionService
    from src.services.sri05_clarification_service import SRI05ClarificationService

    latest_normalization = SRI01NormalizationService(intake_service.db).get_latest_for_request(
        detail.request_code
    )
    sri02_svc = SRI02DuplicateService(intake_service.db)
    latest_duplicates = sri02_svc.get_latest_candidates(detail.request_code)
    latest_duplicate_check = sri02_svc.get_latest_check_meta(detail.request_code)
    latest_classification = SRI03ClassificationService(intake_service.db).get_latest_for_request(
        detail.request_code
    )
    latest_extraction = SRI04ExtractionService(intake_service.db).get_latest_for_request(
        detail.request_code
    )
    latest_clarification_draft = SRI05ClarificationService(
        intake_service.db
    ).get_latest_by_request_code(detail.request_code)
    response = templates.TemplateResponse(
        request=request,
        name="sales/requests/detail.html",
        context={
            "active_tab": "sales_requests",
            "current_user": current_user,
            "detail": detail,
            "active_customers": active_customers,
            "active_sal_assignees": active_sal_assignees,
            "latest_normalization": latest_normalization,
            "latest_duplicates": latest_duplicates,
            "latest_duplicate_check": latest_duplicate_check,
            "latest_classification": latest_classification,
            "latest_extraction": latest_extraction,
            "latest_clarification_draft": latest_clarification_draft,
            "once_lookup_token": once_lookup_token,
            "comm_form_data": comm_form_data or {},
            "success_message": success_message,
            "error_message": error_message,
        },
        status_code=status_code,
    )
    apply_no_cache_headers(response)
    return response


@router.get("", response_class=HTMLResponse)
def sales_requests_inbox_view(
    request: Request,
    source: Optional[str] = Query(default=None),
    service_type: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    assigned_user_id: Optional[str] = Query(default=None),
    unassigned: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.MGR.value])),
    service: ServiceRequestIntakeService = Depends(_get_intake_service),
    assignment_service: SalesAssignmentService = Depends(_get_assignment_service),
):
    page_size = 15
    unassigned_only = str(unassigned or "").strip().lower() in {"true", "1", "yes", "on"}
    raw_assignee = str(assigned_user_id or "").strip()
    assignee_id_int = int(raw_assignee) if raw_assignee.isdigit() else None
    items, total = service.list_inbox(
        source=source,
        service_type=service_type,
        status=status_filter,
        assigned_user_id=assignee_id_int,
        unassigned_only=unassigned_only,
        search=search,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total else 1
    active_sal_assignees = assignment_service.list_active_sal_assignees()
    response = templates.TemplateResponse(
        request=request,
        name="sales/requests/inbox.html",
        context={
            "active_tab": "sales_requests",
            "current_user": current_user,
            "items": items,
            "total_items": total,
            "page": page,
            "total_pages": total_pages,
            "active_sal_assignees": active_sal_assignees,
            "filter_source": source or "",
            "filter_service_type": service_type or "",
            "filter_status": status_filter or "",
            "filter_assigned_user_id": str(assignee_id_int) if assignee_id_int is not None else "",
            "filter_unassigned": unassigned_only,
            "filter_search": search or "",
        },
    )
    apply_no_cache_headers(response)
    return response


@router.get("/create", response_class=HTMLResponse)
def sales_requests_create_form(
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    customer_service: CustomerService = Depends(_get_customer_service),
    intake_service: ServiceRequestIntakeService = Depends(_get_intake_service),
):
    active_customers, _ = customer_service.list_customers(status="ACTIVE", page=1, page_size=100)
    response = templates.TemplateResponse(
        request=request,
        name="sales/requests/create.html",
        context={
            "active_tab": "sales_requests",
            "current_user": current_user,
            "active_customers": active_customers,
            "form_data": {
                "service_type": PublicServiceCode.FREIGHT.value,
                "submission_key": intake_service.public_req_service.generate_submission_key(),
                "issue_lookup_token": True,
            },
            "lot_lines": _default_lot_lines(),
            "error_message": None,
        },
    )
    apply_no_cache_headers(response)
    return response


@router.post("/create", response_class=HTMLResponse)
async def sales_requests_create_submit(
    request: Request,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    intake_service: ServiceRequestIntakeService = Depends(_get_intake_service),
    customer_service: CustomerService = Depends(_get_customer_service),
):
    form = await request.form()
    service_type = str(form.get("service_type") or PublicServiceCode.FREIGHT.value).strip().upper()

    lot_descs = form.getlist("lot_desc")
    lot_units = form.getlist("lot_unit")
    lot_qtys = form.getlist("lot_qty")
    lot_lines: List[Dict[str, Any]] = []
    max_len = max(len(lot_descs), len(lot_units), len(lot_qtys))
    for i in range(max_len):
        desc = str(lot_descs[i]).strip() if i < len(lot_descs) else ""
        unit = str(lot_units[i]).strip() if i < len(lot_units) else "KIỆN"
        qty = str(lot_qtys[i]).strip() if i < len(lot_qtys) else ""
        if desc or qty:
            lot_lines.append({"item_description": desc, "counting_unit": unit, "quantity": qty or 1})

    if service_type == PublicServiceCode.WAREHOUSE.value:
        cargo_desc = str(form.get("wh_cargo_description") or "")
        weight_val = form.get("wh_estimated_weight_kg")
    else:
        cargo_desc = str(form.get("freight_cargo_description") or "")
        weight_val = form.get("freight_estimated_weight_kg")

    raw_customer_id = str(form.get("customer_id") or "").strip()
    issue_lookup_token = form.get("issue_lookup_token") in {"true", "on", "1", "yes"}

    raw_payload: Dict[str, Any] = {
        "service_type": service_type,
        "customer_name": str(form.get("customer_name") or ""),
        "contact_name": str(form.get("contact_name") or ""),
        "phone": str(form.get("phone") or ""),
        "email": str(form.get("email") or ""),
        "notes": str(form.get("notes") or ""),
        "submission_key": str(form.get("submission_key") or ""),
        "customer_id": int(raw_customer_id) if raw_customer_id.isdigit() else None,
        "issue_lookup_token": issue_lookup_token,
        "pickup_location": str(form.get("pickup_location") or ""),
        "dropoff_location": str(form.get("dropoff_location") or ""),
        "cargo_description": cargo_desc,
        "estimated_weight_kg": weight_val if str(weight_val or "").strip() else None,
        "expected_pickup_time": str(form.get("expected_pickup_time") or ""),
        "desired_vehicle_type": str(form.get("desired_vehicle_type") or ""),
        "expected_start_time": str(form.get("expected_start_time") or ""),
        "expected_end_time": str(form.get("expected_end_time") or ""),
        "rental_purpose": str(form.get("rental_purpose") or ""),
        "expected_inbound_time": str(form.get("expected_inbound_time") or ""),
        "expected_outbound_time": str(form.get("expected_outbound_time") or ""),
        "lot_lines": lot_lines if service_type == PublicServiceCode.WAREHOUSE.value else [],
    }

    preserved_form: Dict[str, Any] = {key: str(val) if val is not None else "" for key, val in form.items()}
    preserved_form["issue_lookup_token"] = issue_lookup_token

    def _render_error(msg: str) -> HTMLResponse:
        active_customers, _ = customer_service.list_customers(status="ACTIVE", page=1, page_size=100)
        response = templates.TemplateResponse(
            request=request,
            name="sales/requests/create.html",
            context={
                "active_tab": "sales_requests",
                "current_user": current_user,
                "active_customers": active_customers,
                "form_data": preserved_form,
                "lot_lines": lot_lines if lot_lines else _default_lot_lines(),
                "error_message": msg,
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
        apply_no_cache_headers(response)
        return response

    try:
        validated = InternalServiceRequestCreate(**raw_payload)
        created = intake_service.create_internal_request(
            validated.model_dump(),
            actor_user_id=current_user.id,
            actor_username=current_user.username,
        )
    except ValidationError as exc:
        first_msg = exc.errors()[0].get("msg", "Dữ liệu đầu vào không hợp lệ.")
        return _render_error(first_msg)
    except ServiceRequestValidationError as exc:
        msg = "; ".join(exc.field_errors.values()) if exc.field_errors else exc.message
        return _render_error(msg)
    except (BusinessRuleViolationError, EntityNotFoundError) as exc:
        return _render_error(exc.message)

    if created.issued_lookup_token:
        request.session[SESSION_TOKEN_FLASH_KEY] = {
            "code": created.request_code,
            "token": created.issued_lookup_token,
        }
    return RedirectResponse(url=f"/sales/requests/{created.request_code}?created=1", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/{request_code}", response_class=HTMLResponse)
def sales_requests_detail_view(
    request: Request,
    request_code: str,
    created: Optional[str] = Query(default=None),
    attached: Optional[str] = Query(default=None),
    clarified: Optional[str] = Query(default=None),
    transitioned: Optional[str] = Query(default=None),
    token_reissued: Optional[str] = Query(default=None),
    assigned: Optional[str] = Query(default=None),
    comm_logged: Optional[str] = Query(default=None),
    comm_amended: Optional[str] = Query(default=None),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.MGR.value])),
    intake_service: ServiceRequestIntakeService = Depends(_get_intake_service),
    customer_service: CustomerService = Depends(_get_customer_service),
    assignment_service: SalesAssignmentService = Depends(_get_assignment_service),
):
    code_norm = request_code.strip().upper()
    once_token = _pop_once_token(request, code_norm)
    success_message = None
    if created:
        success_message = "Đã tạo yêu cầu dịch vụ nội bộ (INTERNAL) thành công."
    elif attached:
        success_message = "Đã đối chiếu và gắn hồ sơ khách hàng ACTIVE vào yêu cầu."
    elif clarified:
        success_message = "Đã lưu ghi chú làm rõ (TPL-SAL-002); dữ liệu gốc tiếp nhận được giữ nguyên."
    elif transitioned:
        success_message = "Đã cập nhật trạng thái yêu cầu theo máy trạng thái SRS 4.1."
    elif token_reissued:
        success_message = "Đã thu hồi token cũ và cấp token mới sau khi xác minh thủ công."
    elif assigned:
        success_message = "Đã cập nhật người phụ trách SAL và ghi nhận lịch sử kiểm toán BR-17."
    elif comm_logged:
        success_message = "Đã lưu bản ghi trao đổi khách hàng bất biến (SAL-03)."
    elif comm_amended:
        success_message = "Đã bổ sung bản đính chính gắn với bản ghi trao đổi gốc (TPL-SAL-002)."
    elif request.query_params.get("ai_normalized"):
        success_message = "Đã tạo bản xem trước chuẩn hóa SRI-01 (không ghi đè dữ liệu gốc)."
    elif request.query_params.get("ai_reviewed"):
        success_message = "Đã lưu quyết định rà soát A1 và phản hồi cho SRI-01."
    elif request.query_params.get("ai_dup_checked"):
        success_message = "Đã hoàn tất kiểm tra yêu cầu trùng hoặc liên quan (AI SRI-02)."
    elif request.query_params.get("ai_dup_decided"):
        success_message = "Đã ghi nhận quyết định xử lý cảnh báo trùng SRI-02 (không tự gộp hồ sơ)."
    elif request.query_params.get("ai_classified"):
        success_message = "Đã phân loại dịch vụ, ý định và mức ưu tiên (AI SRI-03)."
    elif request.query_params.get("ai_cls_reviewed"):
        success_message = "Đã lưu xác nhận A1 cho kết quả phân loại SRI-03."
    elif request.query_params.get("ai_extracted"):
        success_message = "Đã trích xuất thông tin nghiệp vụ (AI SRI-04) kèm span nguồn."
    elif request.query_params.get("ai_ext_reviewed"):
        success_message = "Đã lưu xác nhận/chỉnh sửa từng trường trích xuất SRI-04."

    try:
        return _render_detail(
            request,
            intake_service=intake_service,
            customer_service=customer_service,
            assignment_service=assignment_service,
            current_user=current_user,
            request_code=code_norm,
            once_lookup_token=once_token,
            success_message=success_message,
        )
    except EntityNotFoundError as exc:
        return templates.TemplateResponse(
            request=request,
            name="error/404.html",
            context={"current_user": current_user, "error": exc.message},
            status_code=status.HTTP_404_NOT_FOUND,
        )


@router.post("/{request_code}/customer", response_class=HTMLResponse)
def sales_requests_attach_customer_submit(
    request: Request,
    request_code: str,
    customer_id: int = Form(...),
    version: int = Form(...),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    intake_service: ServiceRequestIntakeService = Depends(_get_intake_service),
    customer_service: CustomerService = Depends(_get_customer_service),
):
    code_norm = request_code.strip().upper()
    try:
        intake_service.attach_customer(
            code_norm,
            customer_id=customer_id,
            version=version,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
        )
    except ConcurrencyConflictError as exc:
        return _render_detail(
            request,
            intake_service=intake_service,
            customer_service=customer_service,
            current_user=current_user,
            request_code=code_norm,
            error_message=exc.message,
            status_code=status.HTTP_409_CONFLICT,
        )
    except BusinessRuleViolationError as exc:
        return _render_detail(
            request,
            intake_service=intake_service,
            customer_service=customer_service,
            current_user=current_user,
            request_code=code_norm,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(url=f"/sales/requests/{code_norm}?attached=1", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{request_code}/clarifications", response_class=HTMLResponse)
def sales_requests_add_clarification_submit(
    request: Request,
    request_code: str,
    contact_channel: str = Form("PHONE"),
    summary: str = Form(...),
    version: int = Form(...),
    supplemental_key: Optional[str] = Form(None),
    supplemental_value: Optional[str] = Form(None),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    intake_service: ServiceRequestIntakeService = Depends(_get_intake_service),
    customer_service: CustomerService = Depends(_get_customer_service),
):
    code_norm = request_code.strip().upper()
    supp: Optional[Dict[str, Any]] = None
    k = (supplemental_key or "").strip()
    v = (supplemental_value or "").strip()
    if k and v:
        supp = {k: float(v) if k == "estimated_weight_kg" and v.replace(".", "", 1).isdigit() else v}

    try:
        intake_service.add_clarification(
            code_norm,
            contact_channel=contact_channel,
            summary=summary,
            supplemental_details=supp,
            version=version,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
        )
    except ConcurrencyConflictError as exc:
        return _render_detail(
            request,
            intake_service=intake_service,
            customer_service=customer_service,
            current_user=current_user,
            request_code=code_norm,
            error_message=exc.message,
            status_code=status.HTTP_409_CONFLICT,
        )
    except BusinessRuleViolationError as exc:
        return _render_detail(
            request,
            intake_service=intake_service,
            customer_service=customer_service,
            current_user=current_user,
            request_code=code_norm,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(url=f"/sales/requests/{code_norm}?clarified=1", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{request_code}/status", response_class=HTMLResponse)
def sales_requests_transition_status_submit(
    request: Request,
    request_code: str,
    target_status: str = Form(...),
    version: int = Form(...),
    reason: Optional[str] = Form(None),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    intake_service: ServiceRequestIntakeService = Depends(_get_intake_service),
    customer_service: CustomerService = Depends(_get_customer_service),
):
    code_norm = request_code.strip().upper()
    try:
        intake_service.transition_status(
            code_norm,
            target_status=target_status,
            reason=reason,
            version=version,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
        )
    except ConcurrencyConflictError as exc:
        return _render_detail(
            request,
            intake_service=intake_service,
            customer_service=customer_service,
            current_user=current_user,
            request_code=code_norm,
            error_message=exc.message,
            status_code=status.HTTP_409_CONFLICT,
        )
    except BusinessRuleViolationError as exc:
        return _render_detail(
            request,
            intake_service=intake_service,
            customer_service=customer_service,
            current_user=current_user,
            request_code=code_norm,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(url=f"/sales/requests/{code_norm}?transitioned=1", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{request_code}/token/reissue-verified", response_class=HTMLResponse)
def sales_requests_reissue_verified_submit(
    request: Request,
    request_code: str,
    verification_method: str = Form(...),
    reason: str = Form(...),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    intake_service: ServiceRequestIntakeService = Depends(_get_intake_service),
    customer_service: CustomerService = Depends(_get_customer_service),
):
    code_norm = request_code.strip().upper()
    try:
        result = intake_service.reissue_token_with_verification(
            code_norm,
            verification_method=verification_method,
            reason=reason,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
        )
    except BusinessRuleViolationError as exc:
        return _render_detail(
            request,
            intake_service=intake_service,
            customer_service=customer_service,
            assignment_service=assignment_service,
            current_user=current_user,
            request_code=code_norm,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    except EntityNotFoundError as exc:
        return templates.TemplateResponse(
            request=request,
            name="error/404.html",
            context={"current_user": current_user, "error": exc.message},
            status_code=status.HTTP_404_NOT_FOUND,
        )

    if result.issued_lookup_token:
        request.session[SESSION_TOKEN_FLASH_KEY] = {
            "code": result.request_code,
            "token": result.issued_lookup_token,
        }
    return RedirectResponse(url=f"/sales/requests/{code_norm}?token_reissued=1", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{request_code}/assign", response_class=HTMLResponse)
def sales_requests_assign_submit(
    request: Request,
    request_code: str,
    assignee_user_id: int = Form(...),
    version: int = Form(...),
    reason: Optional[str] = Form(None),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    intake_service: ServiceRequestIntakeService = Depends(_get_intake_service),
    customer_service: CustomerService = Depends(_get_customer_service),
    assignment_service: SalesAssignmentService = Depends(_get_assignment_service),
):
    code_norm = request_code.strip().upper()
    try:
        assignment_service.assign_request(
            code_norm,
            assignee_user_id=assignee_user_id,
            version=version,
            reason=reason,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
        )
    except ConcurrencyConflictError as exc:
        return _render_detail(
            request,
            intake_service=intake_service,
            customer_service=customer_service,
            assignment_service=assignment_service,
            current_user=current_user,
            request_code=code_norm,
            error_message=exc.message,
            status_code=status.HTTP_409_CONFLICT,
        )
    except (BusinessRuleViolationError, EntityNotFoundError) as exc:
        return _render_detail(
            request,
            intake_service=intake_service,
            customer_service=customer_service,
            assignment_service=assignment_service,
            current_user=current_user,
            request_code=code_norm,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(url=f"/sales/requests/{code_norm}?assigned=1", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{request_code}/communications", response_class=HTMLResponse)
def sales_requests_add_communication_submit(
    request: Request,
    request_code: str,
    contact_channel: str = Form("PHONE"),
    content: str = Form(...),
    actual_contact_at: Optional[str] = Form(None),
    next_action: Optional[str] = Form(None),
    next_follow_up_at: Optional[str] = Form(None),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    intake_service: ServiceRequestIntakeService = Depends(_get_intake_service),
    customer_service: CustomerService = Depends(_get_customer_service),
    assignment_service: SalesAssignmentService = Depends(_get_assignment_service),
):
    code_norm = request_code.strip().upper()
    preserved = {
        "contact_channel": contact_channel,
        "content": content,
        "actual_contact_at": actual_contact_at or "",
        "next_action": next_action or "",
        "next_follow_up_at": next_follow_up_at or "",
    }
    try:
        assignment_service.add_communication_log(
            code_norm,
            contact_channel=contact_channel,
            content=content,
            actual_contact_at=actual_contact_at,
            next_action=next_action,
            next_follow_up_at=next_follow_up_at,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
        )
    except BusinessRuleViolationError as exc:
        return _render_detail(
            request,
            intake_service=intake_service,
            customer_service=customer_service,
            assignment_service=assignment_service,
            current_user=current_user,
            request_code=code_norm,
            comm_form_data=preserved,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(url=f"/sales/requests/{code_norm}?comm_logged=1", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{request_code}/communications/{log_id}/amend", response_class=HTMLResponse)
def sales_requests_amend_communication_submit(
    request: Request,
    request_code: str,
    log_id: int,
    contact_channel: str = Form("OTHER"),
    content: str = Form(...),
    amendment_reason: str = Form(...),
    actual_contact_at: Optional[str] = Form(None),
    next_action: Optional[str] = Form(None),
    next_follow_up_at: Optional[str] = Form(None),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    intake_service: ServiceRequestIntakeService = Depends(_get_intake_service),
    customer_service: CustomerService = Depends(_get_customer_service),
    assignment_service: SalesAssignmentService = Depends(_get_assignment_service),
):
    code_norm = request_code.strip().upper()
    try:
        assignment_service.add_communication_amendment(
            code_norm,
            parent_log_id=log_id,
            contact_channel=contact_channel,
            content=content,
            amendment_reason=amendment_reason,
            actual_contact_at=actual_contact_at,
            next_action=next_action,
            next_follow_up_at=next_follow_up_at,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
        )
    except (BusinessRuleViolationError, EntityNotFoundError) as exc:
        return _render_detail(
            request,
            intake_service=intake_service,
            customer_service=customer_service,
            assignment_service=assignment_service,
            current_user=current_user,
            request_code=code_norm,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(url=f"/sales/requests/{code_norm}?comm_amended=1", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{request_code}/ai-normalize", response_class=HTMLResponse)
def sales_requests_ai_normalize_submit(
    request: Request,
    request_code: str,
    source_text: Optional[str] = Form(None),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    intake_service: ServiceRequestIntakeService = Depends(_get_intake_service),
    customer_service: CustomerService = Depends(_get_customer_service),
    assignment_service: SalesAssignmentService = Depends(_get_assignment_service),
):
    from src.services.sri01_normalization_service import SRI01NormalizationService

    code_norm = request_code.strip().upper()
    try:
        SRI01NormalizationService(intake_service.db).normalize_request(
            code_norm,
            source_text=source_text.strip() if source_text and source_text.strip() else None,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except (BusinessRuleViolationError, EntityNotFoundError) as exc:
        return _render_detail(
            request,
            intake_service=intake_service,
            customer_service=customer_service,
            assignment_service=assignment_service,
            current_user=current_user,
            request_code=code_norm,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(url=f"/sales/requests/{code_norm}?ai_normalized=1", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{request_code}/ai-normalize/{normalization_id}/review", response_class=HTMLResponse)
def sales_requests_ai_normalize_review_submit(
    request: Request,
    request_code: str,
    normalization_id: int,
    decision: str = Form(...),
    final_text: Optional[str] = Form(None),
    review_note: Optional[str] = Form(None),
    version: int = Form(...),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    intake_service: ServiceRequestIntakeService = Depends(_get_intake_service),
    customer_service: CustomerService = Depends(_get_customer_service),
    assignment_service: SalesAssignmentService = Depends(_get_assignment_service),
):
    from src.core.exceptions import ConflictError
    from src.services.sri01_normalization_service import SRI01NormalizationService

    code_norm = request_code.strip().upper()
    try:
        SRI01NormalizationService(intake_service.db).review_normalization(
            normalization_id,
            decision=decision,
            final_text=final_text,
            review_note=review_note,
            version=version,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except (BusinessRuleViolationError, EntityNotFoundError, ConflictError) as exc:
        return _render_detail(
            request,
            intake_service=intake_service,
            customer_service=customer_service,
            assignment_service=assignment_service,
            current_user=current_user,
            request_code=code_norm,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(url=f"/sales/requests/{code_norm}?ai_reviewed=1", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{request_code}/ai-duplicates", response_class=HTMLResponse)
def sales_requests_ai_duplicates_check_submit(
    request: Request,
    request_code: str,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    intake_service: ServiceRequestIntakeService = Depends(_get_intake_service),
    customer_service: CustomerService = Depends(_get_customer_service),
    assignment_service: SalesAssignmentService = Depends(_get_assignment_service),
):
    from src.services.sri02_duplicate_service import SRI02DuplicateService

    code_norm = request_code.strip().upper()
    try:
        SRI02DuplicateService(intake_service.db).check_duplicates(
            code_norm,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except (BusinessRuleViolationError, EntityNotFoundError) as exc:
        return _render_detail(
            request,
            intake_service=intake_service,
            customer_service=customer_service,
            assignment_service=assignment_service,
            current_user=current_user,
            request_code=code_norm,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(url=f"/sales/requests/{code_norm}?ai_dup_checked=1", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{request_code}/ai-duplicates/{candidate_id}/decision", response_class=HTMLResponse)
def sales_requests_ai_duplicates_decision_submit(
    request: Request,
    request_code: str,
    candidate_id: int,
    decision: str = Form(...),
    decision_note: Optional[str] = Form(None),
    version: int = Form(...),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    intake_service: ServiceRequestIntakeService = Depends(_get_intake_service),
    customer_service: CustomerService = Depends(_get_customer_service),
    assignment_service: SalesAssignmentService = Depends(_get_assignment_service),
):
    from src.core.exceptions import ConflictError
    from src.services.sri02_duplicate_service import SRI02DuplicateService

    code_norm = request_code.strip().upper()
    try:
        SRI02DuplicateService(intake_service.db).record_decision(
            candidate_id,
            decision=decision,
            decision_note=decision_note,
            version=version,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except (BusinessRuleViolationError, EntityNotFoundError, ConflictError) as exc:
        return _render_detail(
            request,
            intake_service=intake_service,
            customer_service=customer_service,
            assignment_service=assignment_service,
            current_user=current_user,
            request_code=code_norm,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(url=f"/sales/requests/{code_norm}?ai_dup_decided=1", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{request_code}/ai-classify", response_class=HTMLResponse)
def sales_requests_ai_classify_submit(
    request: Request,
    request_code: str,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    intake_service: ServiceRequestIntakeService = Depends(_get_intake_service),
    customer_service: CustomerService = Depends(_get_customer_service),
    assignment_service: SalesAssignmentService = Depends(_get_assignment_service),
):
    from src.services.sri03_classification_service import SRI03ClassificationService

    code_norm = request_code.strip().upper()
    try:
        SRI03ClassificationService(intake_service.db).classify_request(
            code_norm,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except (BusinessRuleViolationError, EntityNotFoundError) as exc:
        return _render_detail(
            request,
            intake_service=intake_service,
            customer_service=customer_service,
            assignment_service=assignment_service,
            current_user=current_user,
            request_code=code_norm,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(url=f"/sales/requests/{code_norm}?ai_classified=1", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{request_code}/ai-classify/{classification_id}/review", response_class=HTMLResponse)
def sales_requests_ai_classify_review_submit(
    request: Request,
    request_code: str,
    classification_id: int,
    decision: str = Form(...),
    final_service_type: Optional[str] = Form(None),
    final_intent: Optional[str] = Form(None),
    final_priority: Optional[str] = Form(None),
    review_note: Optional[str] = Form(None),
    version: int = Form(...),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    intake_service: ServiceRequestIntakeService = Depends(_get_intake_service),
    customer_service: CustomerService = Depends(_get_customer_service),
    assignment_service: SalesAssignmentService = Depends(_get_assignment_service),
):
    from src.core.exceptions import ConflictError
    from src.services.sri03_classification_service import SRI03ClassificationService

    code_norm = request_code.strip().upper()
    try:
        SRI03ClassificationService(intake_service.db).review_classification(
            classification_id,
            decision=decision,
            final_service_type=final_service_type,
            final_intent=final_intent,
            final_priority=final_priority,
            review_note=review_note,
            version=version,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except (BusinessRuleViolationError, EntityNotFoundError, ConflictError) as exc:
        return _render_detail(
            request,
            intake_service=intake_service,
            customer_service=customer_service,
            assignment_service=assignment_service,
            current_user=current_user,
            request_code=code_norm,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(url=f"/sales/requests/{code_norm}?ai_cls_reviewed=1", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{request_code}/ai-extract", response_class=HTMLResponse)
def sales_requests_ai_extract_submit(
    request: Request,
    request_code: str,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    intake_service: ServiceRequestIntakeService = Depends(_get_intake_service),
    customer_service: CustomerService = Depends(_get_customer_service),
    assignment_service: SalesAssignmentService = Depends(_get_assignment_service),
):
    from src.services.sri04_extraction_service import SRI04ExtractionService

    code_norm = request_code.strip().upper()
    try:
        SRI04ExtractionService(intake_service.db).extract_request(
            code_norm,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except (BusinessRuleViolationError, EntityNotFoundError) as exc:
        return _render_detail(
            request,
            intake_service=intake_service,
            customer_service=customer_service,
            assignment_service=assignment_service,
            current_user=current_user,
            request_code=code_norm,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(url=f"/sales/requests/{code_norm}?ai_extracted=1", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{request_code}/ai-extract/{extraction_id}/review", response_class=HTMLResponse)
async def sales_requests_ai_extract_review_submit(
    request: Request,
    request_code: str,
    extraction_id: int,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    intake_service: ServiceRequestIntakeService = Depends(_get_intake_service),
    customer_service: CustomerService = Depends(_get_customer_service),
    assignment_service: SalesAssignmentService = Depends(_get_assignment_service),
):
    from src.core.exceptions import ConflictError
    from src.schemas.ai_sri04 import FieldReviewUpdate
    from src.services.sri04_extraction_service import SRI04ExtractionService

    form = await request.form()
    decision = str(form.get("decision") or "CONFIRMED")
    version = int(form.get("version") or 1)
    review_note = str(form.get("review_note") or "") or None
    field_updates = []
    for k, v in form.items():
        if k.startswith("field_val__"):
            fname = k.replace("field_val__", "", 1)
            orig = str(form.get(f"field_orig__{fname}") or "")
            new_val = str(v)
            st = "CORRECTED" if new_val.strip() != orig.strip() else "CONFIRMED"
            field_updates.append(FieldReviewUpdate(field_name=fname, value=new_val, status=st))

    code_norm = request_code.strip().upper()
    try:
        SRI04ExtractionService(intake_service.db).review_extraction(
            extraction_id,
            decision=decision,
            field_updates=field_updates,
            review_note=review_note,
            version=version,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except (BusinessRuleViolationError, EntityNotFoundError, ConflictError) as exc:
        return _render_detail(
            request,
            intake_service=intake_service,
            customer_service=customer_service,
            assignment_service=assignment_service,
            current_user=current_user,
            request_code=code_norm,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(url=f"/sales/requests/{code_norm}?ai_ext_reviewed=1", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{request_code}/ai-clarify", response_class=HTMLResponse)
async def sales_requests_ai_clarify_submit(
    request: Request,
    request_code: str,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    intake_service: ServiceRequestIntakeService = Depends(_get_intake_service),
    customer_service: CustomerService = Depends(_get_customer_service),
    assignment_service: SalesAssignmentService = Depends(_get_assignment_service),
):
    from src.services.sri05_clarification_service import SRI05ClarificationService

    code_norm = request_code.strip().upper()
    try:
        SRI05ClarificationService(intake_service.db).generate_clarification(
            request_code=code_norm,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except (BusinessRuleViolationError, EntityNotFoundError) as exc:
        return _render_detail(
            request,
            intake_service=intake_service,
            customer_service=customer_service,
            assignment_service=assignment_service,
            current_user=current_user,
            request_code=code_norm,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(
        url=f"/sales/requests/{code_norm}?clarify_generated=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/{request_code}/ai-clarify/{draft_id}/review", response_class=HTMLResponse)
async def sales_requests_ai_clarify_review_submit(
    request: Request,
    request_code: str,
    draft_id: int,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    intake_service: ServiceRequestIntakeService = Depends(_get_intake_service),
    customer_service: CustomerService = Depends(_get_customer_service),
    assignment_service: SalesAssignmentService = Depends(_get_assignment_service),
):
    from src.core.exceptions import ConflictError
    from src.schemas.ai_sri05 import ClarificationReviewInput
    from src.services.sri05_clarification_service import SRI05ClarificationService

    form = await request.form()
    action = str(form.get("action") or "ACCEPTED")
    version = int(form.get("version") or 1)
    raw_rating = str(form.get("usefulness_rating") or "").strip()
    usefulness_rating = int(raw_rating) if raw_rating.isdigit() else None
    review_note = str(form.get("review_note") or "").strip() or None
    final_summary = str(form.get("final_handover_summary") or "").strip() or None
    raw_questions = str(form.get("final_questions_text") or "").strip()
    final_questions = (
        [line.strip() for line in raw_questions.splitlines() if line.strip()]
        if raw_questions
        else None
    )

    code_norm = request_code.strip().upper()
    try:
        SRI05ClarificationService(intake_service.db).review_clarification(
            draft_id=draft_id,
            payload=ClarificationReviewInput(
                action=action,  # type: ignore[arg-type]
                final_questions=final_questions,
                final_handover_summary=final_summary,
                usefulness_rating=usefulness_rating,
                review_note=review_note,
                version=version,
            ),
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except (BusinessRuleViolationError, EntityNotFoundError, ConflictError) as exc:
        return _render_detail(
            request,
            intake_service=intake_service,
            customer_service=customer_service,
            assignment_service=assignment_service,
            current_user=current_user,
            request_code=code_norm,
            error_message=exc.message,
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return RedirectResponse(
        url=f"/sales/requests/{code_norm}?clarify_reviewed=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )
