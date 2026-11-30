from datetime import datetime
import math
from typing import Dict, List, Optional
import uuid
from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import (
    BusinessRuleViolationError,
    ConflictError,
    EntityNotFoundError,
    ScheduleConflictError,
)
from src.core.security import apply_no_cache_headers, require_role
from src.core.templates import templates
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.rental import (
    AvailableTruckItem,
    RentalAvailabilityQuery,
    RentalCompleteRequest,
    RentalCompletionExceptionCreateRequest,
    RentalCompletionExceptionReviewRequest,
    RentalHandoverNoteCreateRequest,
    RentalHandoverRequest,
    RentalModifyReservationRequest,
    RentalReleaseReservationRequest,
    RentalReserveRequest,
    RentalReturnNoteCreateRequest,
    RentalReturnRequest,
)
from src.services.rental_reservation_service import (
    RentalReservationService,
    UploadedRentalFile,
)

router = APIRouter(tags=["Vehicle Rental Reservation Web (RNT-01)"])
_READ_ROLES = [UserRole.DSP.value, UserRole.SAL.value, UserRole.MGR.value]


def _get_rental_service(db: Session = Depends(get_db)) -> RentalReservationService:
    return RentalReservationService(db)


def _parse_optional_dt(raw: Optional[str]) -> Optional[datetime]:
    text = (raw or "").strip()
    if not text:
        return None
    return datetime.fromisoformat(text.replace(" ", "T"))


def _parse_optional_int(raw: Optional[str]) -> Optional[int]:
    text = (raw or "").strip()
    if not text:
        return None
    return int(text)


@router.get("/rentals", response_class=HTMLResponse)
def rentals_list_view(
    request: Request,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: RentalReservationService = Depends(_get_rental_service),
):
    page_size = 15
    items, total = service.list_rentals(
        status=status_filter,
        search=search,
        page=page,
        page_size=page_size,
        actor_role=current_user.role,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total else 1
    resp = templates.TemplateResponse(
        request=request,
        name="rentals/list.html",
        context={
            "active_tab": "rentals",
            "current_user": current_user,
            "items": items,
            "total_items": total,
            "page": page,
            "total_pages": total_pages,
            "filter_status": status_filter or "",
            "filter_search": search or "",
        },
    )
    apply_no_cache_headers(resp)
    return resp


@router.get("/rentals/{rental_code}", response_class=HTMLResponse)
def rentals_detail_view(
    request: Request,
    rental_code: str,
    truck_type: Optional[str] = Query(default=None),
    min_capacity_kg: Optional[str] = Query(default=None),
    start_time: Optional[str] = Query(default=None),
    end_time: Optional[str] = Query(default=None),
    reserved: Optional[str] = Query(default=None),
    modified: Optional[str] = Query(default=None),
    released: Optional[str] = Query(default=None),
    handed_over: Optional[str] = Query(default=None),
    replay: Optional[str] = Query(default=None),
    note_added: Optional[str] = Query(default=None),
    returned: Optional[str] = Query(default=None),
    maint_blocked: Optional[str] = Query(default=None),
    return_note_added: Optional[str] = Query(default=None),
    completed: Optional[str] = Query(default=None),
    exception_created: Optional[str] = Query(default=None),
    exception_decided: Optional[str] = Query(default=None),
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: RentalReservationService = Depends(_get_rental_service),
):
    code_norm = rental_code.strip().upper()
    try:
        detail = service.get_rental_detail(code_norm, actor_role=current_user.role)
    except EntityNotFoundError as exc:
        resp = templates.TemplateResponse(
            request=request,
            name="error/404.html",
            context={"current_user": current_user, "error": exc.message},
            status_code=status.HTTP_404_NOT_FOUND,
        )
        apply_no_cache_headers(resp)
        return resp

    default_start = detail.reserved_start_iso or detail.expected_start_iso
    default_end = detail.reserved_end_iso or detail.expected_end_iso
    effective_start = (start_time or "").strip() or default_start
    effective_end = (end_time or "").strip() or default_end
    filter_type = (truck_type or "").strip()
    filter_cap = (min_capacity_kg or "").strip()

    available_trucks: List[AvailableTruckItem] = []
    search_error: Optional[str] = None
    http_status = status.HTTP_200_OK

    if current_user.role == UserRole.DSP.value and (detail.can_reserve or detail.can_modify_reservation):
        try:
            cap_val = _parse_optional_int(filter_cap) if filter_cap else None
            q = RentalAvailabilityQuery(
                truck_type=filter_type or None,
                min_capacity_kg=cap_val,
                start_time=_parse_optional_dt(effective_start),
                end_time=_parse_optional_dt(effective_end),
            )
            mode = "modify" if detail.can_modify_reservation else "reserve"
            available_trucks = service.search_available_trucks(
                code_norm, q, actor_role=current_user.role, mode=mode
            )
        except (ValueError, ValidationError, BusinessRuleViolationError) as exc:
            msg = exc.message if hasattr(exc, "message") else "Tiêu chí lọc xe hoặc khung thời gian chưa hợp lệ."
            search_error = msg
            http_status = status.HTTP_400_BAD_REQUEST

    success_message = None
    if reserved == "replay":
        success_message = f"Yêu cầu giữ xe cho {detail.rental_code} đã được ghi nhận trước đó — không tạo thêm giữ chỗ trùng (NFR-05)."
    elif reserved:
        success_message = (
            f"Đã giữ xe {detail.assigned_truck_plate or ''} cho hồ sơ {detail.rental_code} (RESERVED) "
            f"trên nguồn lịch dùng chung."
        )
    elif modified:
        success_message = (
            f"Đã cập nhật giữ xe {detail.assigned_truck_plate or ''} "
            f"({detail.reserved_start_display} → {detail.reserved_end_display}) cho hồ sơ {detail.rental_code} (RNT-02)."
        )
    elif released:
        success_message = (
            f"Đã bỏ giữ xe và đưa hồ sơ {detail.rental_code} về UNASSIGNED; đơn dịch vụ giữ nguyên CONFIRMED (nếu hủy đơn thực hiện qua SAL-09)."
        )
    elif handed_over and replay:
        success_message = (
            f"Yêu cầu bàn giao cho {detail.rental_code} đã được ghi nhận trước đó — hệ thống trả về biên bản đã chốt (NFR-05)."
        )
    elif handed_over:
        success_message = (
            f"Đã xác nhận biên bản bàn giao xe {detail.assigned_truck_plate or ''} cho {detail.handover_receiver_name or ''} "
            f"(HANDED_OVER / đơn IN_PROGRESS)."
        )
    elif note_added:
        success_message = f"Đã thêm ghi chú bổ sung vào biên bản bàn giao {detail.rental_code}."
    elif returned and replay:
        success_message = (
            f"Yêu cầu ghi nhận trả xe cho {detail.rental_code} đã được ghi nhận trước đó — giữ nguyên biên bản nhận lại (NFR-05)."
        )
    elif returned:
        late_txt = (
            f" (trả muộn {detail.late_duration_display}; không tự phạt — đề nghị phụ phí qua SAL-08 nếu cần)"
            if detail.late_minutes > 0 and detail.late_duration_display
            else ""
        )
        maint_txt = (
            " Trạng thái xe đã chuyển sang MAINTENANCE (TRN-01)."
            if detail.return_needs_maintenance and not maint_blocked
            else ""
        )
        success_message = (
            f"Đã ghi nhận trả xe {detail.assigned_truck_plate or ''} (RETURNED) và giải phóng lịch sử dụng xe lúc "
            f"{detail.actual_return_at_display or ''}{late_txt}.{maint_txt}"
        )
    elif return_note_added:
        success_message = f"Đã thêm ghi chú bổ sung vào biên bản nhận lại {detail.rental_code}."
    elif completed and replay:
        success_message = (
            f"Yêu cầu hoàn tất hồ sơ {detail.rental_code} đã được xử lý trước đó — giữ nguyên trạng thái COMPLETED (NFR-05)."
        )
    elif completed:
        success_message = (
            f"Đã chốt hoàn tất hồ sơ {detail.rental_code} (COMPLETED) và đồng bộ đơn {detail.order_code or ''} "
            "sang COMPLETED với số dư thanh toán giữ nguyên."
        )
    elif exception_created:
        success_message = (
            f"Đã lập chứng từ bổ sung ngoại lệ cho hồ sơ {detail.rental_code} (PENDING chờ MGR phê duyệt); "
            "hồ sơ thuê giữ nguyên COMPLETED."
        )
    elif exception_decided:
        success_message = (
            f"Quản lý (MGR) đã ghi nhận quyết định xử lý chứng từ bổ sung ngoại lệ trên hồ sơ {detail.rental_code}."
        )

    warning_message = None
    if returned and maint_blocked and detail.assigned_truck_id:
        warning_message = (
            f"Hồ sơ {detail.rental_code} đã trả xe thành công (RETURNED), nhưng xe {detail.assigned_truck_plate or ''} "
            "chưa chuyển sang MAINTENANCE vì vẫn còn lịch đặt giữ / phân công trong tương lai (TRN-01 / BR-09). "
            "Vui lòng xử lý lịch tương lai rồi cập nhật trạng thái xe."
        )
        # Re-read truck future bookings so UI shows exact conflicts
        from src.models.booking import ResourceType as _RT

        fut = service.booking_repo.get_future_or_active_bookings(_RT.TRUCK.value, detail.assigned_truck_id)
        detail.maintenance_conflicting_bookings = service._serialize_conflicts(fut)
        detail.maintenance_block_reason = warning_message

    resp = templates.TemplateResponse(
        request=request,
        name="rentals/detail.html",
        context={
            "active_tab": "rentals",
            "current_user": current_user,
            "detail": detail,
            "available_trucks": available_trucks,
            "filter_truck_type": filter_type,
            "filter_min_capacity_kg": filter_cap,
            "filter_start_time": effective_start,
            "filter_end_time": effective_end,
            "reserve_form_data": {},
            "modify_form_data": {},
            "release_form_data": {},
            "handover_form_data": {
                "actual_handover_at": detail.reserved_start_iso or "",
                "receiver_name": detail.recipient_name,
                "receiver_phone": detail.recipient_phone,
                "idempotency_key": uuid.uuid4().hex,
            },
            "handover_note_form_data": {},
            "return_form_data": {
                "actual_return_at": "",
                "return_person_name": detail.handover_receiver_name or detail.recipient_name,
                "return_person_phone": detail.handover_receiver_phone or detail.recipient_phone,
                "idempotency_key": uuid.uuid4().hex,
            },
            "return_note_form_data": {},
            "completion_form_data": {
                "completion_note": "",
                "idempotency_key": uuid.uuid4().hex,
            },
            "exception_form_data": {"idempotency_key": uuid.uuid4().hex},
            "exception_review_form_data": {},
            "conflicting_bookings": [],
            "success_message": success_message,
            "warning_message": warning_message,
            "error_message": search_error,
        },
        status_code=http_status,
    )
    apply_no_cache_headers(resp)
    return resp


@router.post("/rentals/{rental_code}/reserve", response_class=HTMLResponse)
def rentals_reserve_submit(
    request: Request,
    rental_code: str,
    truck_id: str = Form(""),
    start_time: str = Form(""),
    end_time: str = Form(""),
    notes: Optional[str] = Form(default=None),
    version: int = Form(...),
    current_user: UserSession = Depends(require_role([UserRole.DSP.value])),
    service: RentalReservationService = Depends(_get_rental_service),
):
    code_norm = rental_code.strip().upper()
    preserved: Dict[str, str] = {
        "truck_id": truck_id,
        "start_time": start_time,
        "end_time": end_time,
        "notes": notes or "",
    }

    def _render_err(
        msg: str,
        http_status: int,
        conflicts: Optional[List[dict]] = None,
    ) -> HTMLResponse:
        try:
            detail = service.get_rental_detail(code_norm, actor_role=current_user.role)
        except EntityNotFoundError as exc:
            r404 = templates.TemplateResponse(
                request=request,
                name="error/404.html",
                context={"current_user": current_user, "error": exc.message},
                status_code=status.HTTP_404_NOT_FOUND,
            )
            apply_no_cache_headers(r404)
            return r404

        avail: List[AvailableTruckItem] = []
        eff_start = start_time.strip() or detail.expected_start_iso
        eff_end = end_time.strip() or detail.expected_end_iso
        if detail.can_reserve:
            try:
                avail = service.search_available_trucks(
                    code_norm,
                    RentalAvailabilityQuery(
                        start_time=_parse_optional_dt(eff_start),
                        end_time=_parse_optional_dt(eff_end),
                    ),
                    actor_role=current_user.role,
                )
            except (ValueError, ValidationError, BusinessRuleViolationError):
                avail = []

        resp = templates.TemplateResponse(
            request=request,
            name="rentals/detail.html",
            context={
                "active_tab": "rentals",
                "current_user": current_user,
                "detail": detail,
                "available_trucks": avail,
                "filter_truck_type": "",
                "filter_min_capacity_kg": "",
                "filter_start_time": eff_start,
                "filter_end_time": eff_end,
                "reserve_form_data": preserved,
                "modify_form_data": {},
                "release_form_data": {},
                "conflicting_bookings": conflicts or [],
                "success_message": None,
                "error_message": msg,
            },
            status_code=http_status,
        )
        apply_no_cache_headers(resp)
        return resp

    try:
        try:
            t_id = int((truck_id or "").strip())
            parsed_start = datetime.fromisoformat(start_time.strip().replace(" ", "T"))
            parsed_end = datetime.fromisoformat(end_time.strip().replace(" ", "T"))
        except ValueError as exc:
            raise BusinessRuleViolationError("Vui lòng chọn xe tải và nhập khung thời gian hợp lệ.") from exc

        req_payload = RentalReserveRequest(
            truck_id=t_id,
            start_time=parsed_start,
            end_time=parsed_end,
            notes=notes,
            version=version,
        )
        result = service.reserve_vehicle(
            code_norm,
            req_payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except ValidationError as exc:
        first_err = exc.errors()[0].get("msg", "Dữ liệu giữ xe chưa hợp lệ.")
        return _render_err(first_err, status.HTTP_400_BAD_REQUEST)
    except ScheduleConflictError as exc:
        return _render_err(exc.message, status.HTTP_409_CONFLICT, conflicts=exc.conflicting_bookings)
    except ConflictError as exc:
        return _render_err(exc.message, status.HTTP_409_CONFLICT)
    except EntityNotFoundError as exc:
        return _render_err(exc.message, status.HTTP_404_NOT_FOUND)
    except BusinessRuleViolationError as exc:
        return _render_err(exc.message, status.HTTP_400_BAD_REQUEST)

    suffix = "replay" if result.idempotent_replay else "1"
    return RedirectResponse(
        url=f"/rentals/{code_norm}?reserved={suffix}",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/rentals/{rental_code}/modify-reservation", response_class=HTMLResponse)
def rentals_modify_reservation_submit(
    request: Request,
    rental_code: str,
    truck_id: str = Form(""),
    start_time: str = Form(""),
    end_time: str = Form(""),
    reason: str = Form(""),
    customer_communication_note: str = Form(""),
    version: int = Form(...),
    current_user: UserSession = Depends(require_role([UserRole.DSP.value])),
    service: RentalReservationService = Depends(_get_rental_service),
):
    code_norm = rental_code.strip().upper()
    preserved: Dict[str, str] = {
        "truck_id": truck_id,
        "start_time": start_time,
        "end_time": end_time,
        "reason": reason,
        "customer_communication_note": customer_communication_note,
    }

    def _render_err(
        msg: str,
        http_status: int,
        conflicts: Optional[List[dict]] = None,
    ) -> HTMLResponse:
        try:
            detail = service.get_rental_detail(code_norm, actor_role=current_user.role)
        except EntityNotFoundError as exc:
            r404 = templates.TemplateResponse(
                request=request,
                name="error/404.html",
                context={"current_user": current_user, "error": exc.message},
                status_code=status.HTTP_404_NOT_FOUND,
            )
            apply_no_cache_headers(r404)
            return r404

        avail: List[AvailableTruckItem] = []
        eff_start = start_time.strip() or detail.reserved_start_iso or detail.expected_start_iso
        eff_end = end_time.strip() or detail.reserved_end_iso or detail.expected_end_iso
        if detail.can_modify_reservation:
            try:
                avail = service.search_available_trucks(
                    code_norm,
                    RentalAvailabilityQuery(
                        start_time=_parse_optional_dt(eff_start),
                        end_time=_parse_optional_dt(eff_end),
                    ),
                    actor_role=current_user.role,
                    mode="modify",
                )
            except (ValueError, ValidationError, BusinessRuleViolationError):
                avail = []

        resp = templates.TemplateResponse(
            request=request,
            name="rentals/detail.html",
            context={
                "active_tab": "rentals",
                "current_user": current_user,
                "detail": detail,
                "available_trucks": avail,
                "filter_truck_type": "",
                "filter_min_capacity_kg": "",
                "filter_start_time": eff_start,
                "filter_end_time": eff_end,
                "reserve_form_data": {},
                "modify_form_data": preserved,
                "release_form_data": {},
                "conflicting_bookings": conflicts or [],
                "success_message": None,
                "error_message": msg,
            },
            status_code=http_status,
        )
        apply_no_cache_headers(resp)
        return resp

    try:
        try:
            t_id = int((truck_id or "").strip())
            parsed_start = datetime.fromisoformat(start_time.strip().replace(" ", "T"))
            parsed_end = datetime.fromisoformat(end_time.strip().replace(" ", "T"))
        except ValueError as exc:
            raise BusinessRuleViolationError("Vui lòng chọn xe tải và nhập khung thời gian mới hợp lệ.") from exc

        req_payload = RentalModifyReservationRequest(
            truck_id=t_id,
            start_time=parsed_start,
            end_time=parsed_end,
            reason=reason,
            customer_communication_note=customer_communication_note,
            version=version,
        )
        service.modify_reservation(
            code_norm,
            req_payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except ValidationError as exc:
        first_err = exc.errors()[0].get("msg", "Thông tin đổi giữ xe chưa hợp lệ.")
        return _render_err(first_err, status.HTTP_400_BAD_REQUEST)
    except ScheduleConflictError as exc:
        return _render_err(exc.message, status.HTTP_409_CONFLICT, conflicts=exc.conflicting_bookings)
    except ConflictError as exc:
        return _render_err(exc.message, status.HTTP_409_CONFLICT)
    except EntityNotFoundError as exc:
        return _render_err(exc.message, status.HTTP_404_NOT_FOUND)
    except BusinessRuleViolationError as exc:
        return _render_err(exc.message, status.HTTP_400_BAD_REQUEST)

    return RedirectResponse(
        url=f"/rentals/{code_norm}?modified=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/rentals/{rental_code}/release-reservation", response_class=HTMLResponse)
def rentals_release_reservation_submit(
    request: Request,
    rental_code: str,
    reason: str = Form(""),
    customer_communication_note: str = Form(""),
    version: int = Form(...),
    current_user: UserSession = Depends(require_role([UserRole.DSP.value])),
    service: RentalReservationService = Depends(_get_rental_service),
):
    code_norm = rental_code.strip().upper()
    preserved: Dict[str, str] = {
        "reason": reason,
        "customer_communication_note": customer_communication_note,
    }

    def _render_err(msg: str, http_status: int) -> HTMLResponse:
        try:
            detail = service.get_rental_detail(code_norm, actor_role=current_user.role)
        except EntityNotFoundError as exc:
            r404 = templates.TemplateResponse(
                request=request,
                name="error/404.html",
                context={"current_user": current_user, "error": exc.message},
                status_code=status.HTTP_404_NOT_FOUND,
            )
            apply_no_cache_headers(r404)
            return r404

        avail: List[AvailableTruckItem] = []
        eff_start = detail.reserved_start_iso or detail.expected_start_iso
        eff_end = detail.reserved_end_iso or detail.expected_end_iso
        if detail.can_modify_reservation:
            try:
                avail = service.search_available_trucks(
                    code_norm,
                    RentalAvailabilityQuery(
                        start_time=_parse_optional_dt(eff_start),
                        end_time=_parse_optional_dt(eff_end),
                    ),
                    actor_role=current_user.role,
                    mode="modify",
                )
            except (ValueError, ValidationError, BusinessRuleViolationError):
                avail = []

        resp = templates.TemplateResponse(
            request=request,
            name="rentals/detail.html",
            context={
                "active_tab": "rentals",
                "current_user": current_user,
                "detail": detail,
                "available_trucks": avail,
                "filter_truck_type": "",
                "filter_min_capacity_kg": "",
                "filter_start_time": eff_start,
                "filter_end_time": eff_end,
                "reserve_form_data": {},
                "modify_form_data": {},
                "release_form_data": preserved,
                "conflicting_bookings": [],
                "success_message": None,
                "error_message": msg,
            },
            status_code=http_status,
        )
        apply_no_cache_headers(resp)
        return resp

    try:
        req_payload = RentalReleaseReservationRequest(
            reason=reason,
            customer_communication_note=customer_communication_note,
            version=version,
        )
        service.release_reservation(
            code_norm,
            req_payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except ValidationError as exc:
        first_err = exc.errors()[0].get("msg", "Thông tin bỏ giữ xe chưa hợp lệ.")
        return _render_err(first_err, status.HTTP_400_BAD_REQUEST)
    except ConflictError as exc:
        return _render_err(exc.message, status.HTTP_409_CONFLICT)
    except EntityNotFoundError as exc:
        return _render_err(exc.message, status.HTTP_404_NOT_FOUND)
    except BusinessRuleViolationError as exc:
        return _render_err(exc.message, status.HTTP_400_BAD_REQUEST)

    return RedirectResponse(
        url=f"/rentals/{code_norm}?released=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )


def _render_handover_error(
    request: Request,
    *,
    service: RentalReservationService,
    current_user: UserSession,
    code_norm: str,
    msg: str,
    http_status: int,
    handover_form_data: Optional[Dict[str, str]] = None,
    handover_note_form_data: Optional[Dict[str, str]] = None,
    return_note_form_data: Optional[Dict[str, str]] = None,
    completion_form_data: Optional[Dict[str, str]] = None,
    exception_form_data: Optional[Dict[str, str]] = None,
    exception_review_form_data: Optional[Dict[str, str]] = None,
    conflicts: Optional[List[dict]] = None,
) -> HTMLResponse:
    try:
        detail = service.get_rental_detail(code_norm, actor_role=current_user.role)
    except EntityNotFoundError as exc:
        r404 = templates.TemplateResponse(
            request=request,
            name="error/404.html",
            context={"current_user": current_user, "error": exc.message},
            status_code=status.HTTP_404_NOT_FOUND,
        )
        apply_no_cache_headers(r404)
        return r404

    avail: List[AvailableTruckItem] = []
    eff_start = detail.reserved_start_iso or detail.expected_start_iso
    eff_end = detail.reserved_end_iso or detail.expected_end_iso
    if detail.can_modify_reservation:
        try:
            avail = service.search_available_trucks(
                code_norm,
                RentalAvailabilityQuery(
                    start_time=_parse_optional_dt(eff_start),
                    end_time=_parse_optional_dt(eff_end),
                ),
                actor_role=current_user.role,
                mode="modify",
            )
        except (ValueError, ValidationError, BusinessRuleViolationError):
            avail = []

    resp = templates.TemplateResponse(
        request=request,
        name="rentals/detail.html",
        context={
            "active_tab": "rentals",
            "current_user": current_user,
            "detail": detail,
            "available_trucks": avail,
            "filter_truck_type": "",
            "filter_min_capacity_kg": "",
            "filter_start_time": eff_start,
            "filter_end_time": eff_end,
            "reserve_form_data": {},
            "modify_form_data": {},
            "release_form_data": {},
            "handover_form_data": handover_form_data or {},
            "handover_note_form_data": handover_note_form_data or {},
            "return_note_form_data": return_note_form_data or {},
            "completion_form_data": completion_form_data or {},
            "exception_form_data": exception_form_data or {},
            "exception_review_form_data": exception_review_form_data or {},
            "conflicting_bookings": conflicts or [],
            "success_message": None,
            "error_message": msg,
        },
        status_code=http_status,
    )
    apply_no_cache_headers(resp)
    return resp


@router.post("/rentals/{rental_code}/handover", response_class=HTMLResponse)
async def rentals_handover_submit(
    request: Request,
    rental_code: str,
    actual_handover_at: str = Form(""),
    receiver_name: str = Form(""),
    receiver_phone: Optional[str] = Form(default=""),
    odometer_km: str = Form(""),
    body_condition: str = Form(""),
    fuel_level: str = Form(""),
    accessories: str = Form(""),
    idempotency_key: Optional[str] = Form(default=None),
    identity_verification_required: Optional[str] = Form(default=None),
    identity_verification_note: Optional[str] = Form(default=None),
    identity_doc_retention_days: Optional[str] = Form(default=None),
    version: int = Form(...),
    files: List[UploadFile] = File(default=[]),
    identity_files: List[UploadFile] = File(default=[]),
    current_user: UserSession = Depends(require_role([UserRole.DSP.value])),
    service: RentalReservationService = Depends(_get_rental_service),
):
    code_norm = rental_code.strip().upper()
    id_req_flag = (identity_verification_required or "").strip().lower() in {"1", "true", "on", "yes"}
    preserved: Dict[str, str] = {
        "actual_handover_at": actual_handover_at,
        "receiver_name": receiver_name,
        "receiver_phone": receiver_phone or "",
        "odometer_km": odometer_km,
        "body_condition": body_condition,
        "fuel_level": fuel_level,
        "accessories": accessories,
        "idempotency_key": idempotency_key or uuid.uuid4().hex,
        "identity_verification_required": "1" if id_req_flag else "",
        "identity_verification_note": identity_verification_note or "",
        "identity_doc_retention_days": identity_doc_retention_days or "",
    }
    try:
        try:
            parsed_dt = datetime.fromisoformat(actual_handover_at.strip().replace(" ", "T"))
        except ValueError as exc:
            raise BusinessRuleViolationError("Thời điểm bàn giao thực tế chưa đúng định dạng.") from exc
        try:
            parsed_odo = int(odometer_km.strip())
        except ValueError as exc:
            raise BusinessRuleViolationError("Số kilomet bàn giao phải là số nguyên không âm.") from exc

        ret_days: Optional[int] = None
        if (identity_doc_retention_days or "").strip():
            try:
                ret_days = int(identity_doc_retention_days.strip())
            except ValueError as exc:
                raise BusinessRuleViolationError("Thời hạn lưu trữ tài liệu phải là số ngày nguyên dương.") from exc

        req_payload = RentalHandoverRequest(
            actual_handover_at=parsed_dt,
            receiver_name=receiver_name,
            receiver_phone=receiver_phone or None,
            odometer_km=parsed_odo,
            body_condition=body_condition,
            fuel_level=fuel_level,
            accessories=accessories,
            idempotency_key=idempotency_key,
            identity_verification_required=id_req_flag,
            identity_verification_note=identity_verification_note,
            identity_doc_retention_days=ret_days,
            version=version,
        )
        uploaded: List[UploadedRentalFile] = []
        for f in files or []:
            uploaded.append(
                UploadedRentalFile(
                    filename=f.filename or "",
                    content=await f.read(),
                    content_type=f.content_type,
                    is_identity_copy=False,
                )
            )
        for f in identity_files or []:
            uploaded.append(
                UploadedRentalFile(
                    filename=f.filename or "",
                    content=await f.read(),
                    content_type=f.content_type,
                    is_identity_copy=True,
                )
            )

        result = service.confirm_handover(
            code_norm,
            req_payload,
            uploaded,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except ValidationError as exc:
        first_err = exc.errors()[0].get("msg", "Dữ liệu biên bản bàn giao chưa hợp lệ.")
        return _render_handover_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=first_err,
            http_status=status.HTTP_400_BAD_REQUEST,
            handover_form_data=preserved,
        )
    except ScheduleConflictError as exc:
        return _render_handover_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_409_CONFLICT,
            handover_form_data=preserved,
            conflicts=exc.conflicting_bookings,
        )
    except ConflictError as exc:
        return _render_handover_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_409_CONFLICT,
            handover_form_data=preserved,
        )
    except EntityNotFoundError as exc:
        return _render_handover_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_404_NOT_FOUND,
            handover_form_data=preserved,
        )
    except BusinessRuleViolationError as exc:
        return _render_handover_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_400_BAD_REQUEST,
            handover_form_data=preserved,
        )

    redirect_url = f"/rentals/{code_norm}?handed_over=1"
    if result.idempotent_replay:
        redirect_url += "&replay=1"
    return RedirectResponse(url=redirect_url, status_code=status.HTTP_303_SEE_OTHER)


@router.post("/rentals/{rental_code}/handover-notes", response_class=HTMLResponse)
def rentals_handover_note_submit(
    request: Request,
    rental_code: str,
    note: str = Form(""),
    current_user: UserSession = Depends(require_role([UserRole.DSP.value])),
    service: RentalReservationService = Depends(_get_rental_service),
):
    code_norm = rental_code.strip().upper()
    preserved = {"note": note}
    try:
        req_payload = RentalHandoverNoteCreateRequest(note=note)
        service.add_handover_note(
            code_norm,
            req_payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except ValidationError as exc:
        first_err = exc.errors()[0].get("msg", "Ghi chú bổ sung chưa hợp lệ.")
        return _render_handover_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=first_err,
            http_status=status.HTTP_400_BAD_REQUEST,
            handover_note_form_data=preserved,
        )
    except EntityNotFoundError as exc:
        return _render_handover_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_404_NOT_FOUND,
            handover_note_form_data=preserved,
        )
    except BusinessRuleViolationError as exc:
        return _render_handover_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_400_BAD_REQUEST,
            handover_note_form_data=preserved,
        )

    return RedirectResponse(
        url=f"/rentals/{code_norm}?note_added=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.get("/rentals/{rental_code}/evidence/{evidence_id}/download")
def rentals_download_evidence_web(
    rental_code: str,
    evidence_id: int,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: RentalReservationService = Depends(_get_rental_service),
):
    full_path, file_name, mime_type = service.get_evidence_download_info(
        rental_code.strip().upper(),
        evidence_id,
        actor_role=current_user.role,
    )
    return FileResponse(full_path, filename=file_name, media_type=mime_type)


@router.post("/rentals/{rental_code}/return", response_class=HTMLResponse)
async def rentals_return_submit(
    request: Request,
    rental_code: str,
    actual_return_at: str = Form(""),
    return_person_name: str = Form(""),
    return_person_phone: Optional[str] = Form(default=""),
    return_odometer_km: str = Form(""),
    return_body_condition: str = Form(""),
    return_fuel_level: str = Form(""),
    return_accessories: str = Form(""),
    needs_maintenance: Optional[str] = Form(default=None),
    maintenance_note: Optional[str] = Form(default=None),
    idempotency_key: Optional[str] = Form(default=None),
    version: int = Form(...),
    files: List[UploadFile] = File(default=[]),
    current_user: UserSession = Depends(require_role([UserRole.DSP.value])),
    service: RentalReservationService = Depends(_get_rental_service),
):
    code_norm = rental_code.strip().upper()
    maint_flag = (needs_maintenance or "").strip().lower() in {"1", "true", "on", "yes"}
    preserved: Dict[str, str] = {
        "actual_return_at": actual_return_at,
        "return_person_name": return_person_name,
        "return_person_phone": return_person_phone or "",
        "return_odometer_km": return_odometer_km,
        "return_body_condition": return_body_condition,
        "return_fuel_level": return_fuel_level,
        "return_accessories": return_accessories,
        "needs_maintenance": "1" if maint_flag else "",
        "maintenance_note": maintenance_note or "",
        "idempotency_key": idempotency_key or uuid.uuid4().hex,
    }

    def _render_return_err(msg: str, http_status: int, conflicts: Optional[List[dict]] = None) -> HTMLResponse:
        resp = _render_handover_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=msg,
            http_status=http_status,
            conflicts=conflicts,
        )
        if http_status != status.HTTP_404_NOT_FOUND:
            # Re-render with return_form_data populated cleanly
            detail = service.get_rental_detail(code_norm, actor_role=current_user.role)
            r = templates.TemplateResponse(
                request=request,
                name="rentals/detail.html",
                context={
                    "active_tab": "rentals",
                    "current_user": current_user,
                    "detail": detail,
                    "available_trucks": [],
                    "filter_truck_type": "",
                    "filter_min_capacity_kg": "",
                    "filter_start_time": detail.reserved_start_iso or detail.expected_start_iso,
                    "filter_end_time": detail.reserved_end_iso or detail.expected_end_iso,
                    "reserve_form_data": {},
                    "modify_form_data": {},
                    "release_form_data": {},
                    "handover_form_data": {},
                    "handover_note_form_data": {},
                    "return_form_data": preserved,
                    "return_note_form_data": {},
                    "conflicting_bookings": conflicts or [],
                    "success_message": None,
                    "warning_message": None,
                    "error_message": msg,
                },
                status_code=http_status,
            )
            apply_no_cache_headers(r)
            return r
        return resp

    try:
        try:
            parsed_dt = datetime.fromisoformat(actual_return_at.strip().replace(" ", "T"))
        except ValueError as exc:
            raise BusinessRuleViolationError("Thời điểm trả xe thực tế chưa đúng định dạng.") from exc
        try:
            parsed_odo = int(return_odometer_km.strip())
        except ValueError as exc:
            raise BusinessRuleViolationError("Số kilomet trả xe phải là số nguyên không âm.") from exc

        req_payload = RentalReturnRequest(
            actual_return_at=parsed_dt,
            return_person_name=return_person_name,
            return_person_phone=return_person_phone or None,
            return_odometer_km=parsed_odo,
            return_body_condition=return_body_condition,
            return_fuel_level=return_fuel_level,
            return_accessories=return_accessories,
            needs_maintenance=maint_flag,
            maintenance_note=maintenance_note,
            idempotency_key=idempotency_key,
            version=version,
        )
        uploaded: List[UploadedRentalFile] = [
            UploadedRentalFile(
                filename=f.filename or "",
                content=await f.read(),
                content_type=f.content_type,
                is_identity_copy=False,
            )
            for f in (files or [])
        ]
        result = service.confirm_return(
            code_norm,
            req_payload,
            uploaded,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except ValidationError as exc:
        return _render_return_err(
            exc.errors()[0].get("msg", "Dữ liệu biên bản trả xe chưa hợp lệ."),
            status.HTTP_400_BAD_REQUEST,
        )
    except ConflictError as exc:
        return _render_return_err(exc.message, status.HTTP_409_CONFLICT)
    except EntityNotFoundError as exc:
        return _render_return_err(exc.message, status.HTTP_404_NOT_FOUND)
    except BusinessRuleViolationError as exc:
        return _render_return_err(exc.message, status.HTTP_400_BAD_REQUEST)

    redirect_url = f"/rentals/{code_norm}?returned=1"
    if result.idempotent_replay:
        redirect_url += "&replay=1"
    if result.maintenance_block_reason:
        redirect_url += "&maint_blocked=1"
    return RedirectResponse(url=redirect_url, status_code=status.HTTP_303_SEE_OTHER)


@router.post("/rentals/{rental_code}/return-notes", response_class=HTMLResponse)
def rentals_return_note_submit(
    request: Request,
    rental_code: str,
    note: str = Form(""),
    current_user: UserSession = Depends(require_role([UserRole.DSP.value])),
    service: RentalReservationService = Depends(_get_rental_service),
):
    code_norm = rental_code.strip().upper()
    preserved = {"note": note}
    try:
        req_payload = RentalReturnNoteCreateRequest(note=note)
        service.add_return_note(
            code_norm,
            req_payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except ValidationError as exc:
        msg = exc.errors()[0].get("msg", "Ghi chú bổ sung nhận lại chưa hợp lệ.")
        return _render_handover_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=msg,
            http_status=status.HTTP_400_BAD_REQUEST,
            return_note_form_data=preserved,
            conflicts=None,
        )
    except EntityNotFoundError as exc:
        return _render_handover_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_404_NOT_FOUND,
            return_note_form_data=preserved,
        )
    except BusinessRuleViolationError as exc:
        return _render_handover_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_400_BAD_REQUEST,
            return_note_form_data=preserved,
        )

    return RedirectResponse(
        url=f"/rentals/{code_norm}?return_note_added=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/rentals/{rental_code}/complete", response_class=HTMLResponse)
def rentals_complete_submit(
    request: Request,
    rental_code: str,
    completion_note: Optional[str] = Form(default=None),
    idempotency_key: Optional[str] = Form(default=None),
    version: int = Form(...),
    current_user: UserSession = Depends(require_role([UserRole.DSP.value])),
    service: RentalReservationService = Depends(_get_rental_service),
):
    code_norm = rental_code.strip().upper()
    preserved: Dict[str, str] = {
        "completion_note": completion_note or "",
        "idempotency_key": idempotency_key or uuid.uuid4().hex,
    }
    try:
        req_payload = RentalCompleteRequest(
            completion_note=completion_note,
            idempotency_key=idempotency_key,
            version=version,
        )
        result = service.confirm_completion(
            code_norm,
            req_payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except ValidationError as exc:
        return _render_handover_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.errors()[0].get("msg", "Dữ liệu hoàn tất hồ sơ chưa hợp lệ."),
            http_status=status.HTTP_400_BAD_REQUEST,
            completion_form_data=preserved,
        )
    except ConflictError as exc:
        return _render_handover_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_409_CONFLICT,
            completion_form_data=preserved,
        )
    except EntityNotFoundError as exc:
        return _render_handover_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_404_NOT_FOUND,
            completion_form_data=preserved,
        )
    except BusinessRuleViolationError as exc:
        return _render_handover_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_400_BAD_REQUEST,
            completion_form_data=preserved,
        )

    redirect_url = f"/rentals/{code_norm}?completed=1"
    if result.idempotent_replay:
        redirect_url += "&replay=1"
    return RedirectResponse(url=redirect_url, status_code=status.HTTP_303_SEE_OTHER)


@router.post("/rentals/{rental_code}/completion-exceptions", response_class=HTMLResponse)
async def rentals_completion_exception_create_submit(
    request: Request,
    rental_code: str,
    category: str = Form("OTHER"),
    title: str = Form(""),
    description: str = Form(""),
    proposed_resolution: str = Form(""),
    reference_amount_vnd: Optional[str] = Form(default=""),
    idempotency_key: Optional[str] = Form(default=None),
    evidence_file: Optional[UploadFile] = File(default=None),
    current_user: UserSession = Depends(require_role([UserRole.DSP.value, UserRole.SAL.value])),
    service: RentalReservationService = Depends(_get_rental_service),
):
    code_norm = rental_code.strip().upper()
    preserved: Dict[str, str] = {
        "category": category,
        "title": title,
        "description": description,
        "proposed_resolution": proposed_resolution,
        "reference_amount_vnd": reference_amount_vnd or "",
        "idempotency_key": idempotency_key or uuid.uuid4().hex,
    }
    try:
        ref_amt: Optional[int] = None
        if (reference_amount_vnd or "").strip():
            try:
                ref_amt = int(reference_amount_vnd.strip())
            except ValueError as exc:
                raise BusinessRuleViolationError("Giá trị tham chiếu phải là số nguyên không âm.") from exc

        req_payload = RentalCompletionExceptionCreateRequest(
            category=category,
            title=title,
            description=description,
            proposed_resolution=proposed_resolution,
            reference_amount_vnd=ref_amt,
            idempotency_key=idempotency_key,
        )
        uploaded: Optional[UploadedRentalFile] = None
        if evidence_file is not None and (evidence_file.filename or "").strip():
            uploaded = UploadedRentalFile(
                filename=evidence_file.filename or "",
                content=await evidence_file.read(),
                content_type=evidence_file.content_type,
                is_identity_copy=False,
            )
        service.create_completion_exception(
            code_norm,
            req_payload,
            evidence_file=uploaded,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except ValidationError as exc:
        return _render_handover_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.errors()[0].get("msg", "Dữ liệu chứng từ ngoại lệ chưa hợp lệ."),
            http_status=status.HTTP_400_BAD_REQUEST,
            exception_form_data=preserved,
        )
    except EntityNotFoundError as exc:
        return _render_handover_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_404_NOT_FOUND,
            exception_form_data=preserved,
        )
    except BusinessRuleViolationError as exc:
        return _render_handover_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_400_BAD_REQUEST,
            exception_form_data=preserved,
        )

    return RedirectResponse(
        url=f"/rentals/{code_norm}?exception_created=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/rentals/{rental_code}/completion-exceptions/{exception_code}/decision", response_class=HTMLResponse)
def rentals_completion_exception_decision_submit(
    request: Request,
    rental_code: str,
    exception_code: str,
    decision: str = Form(...),
    review_notes: str = Form(""),
    version: int = Form(...),
    current_user: UserSession = Depends(require_role([UserRole.MGR.value])),
    service: RentalReservationService = Depends(_get_rental_service),
):
    code_norm = rental_code.strip().upper()
    preserved: Dict[str, str] = {
        "exception_code": exception_code.strip().upper(),
        "decision": decision,
        "review_notes": review_notes,
    }
    try:
        req_payload = RentalCompletionExceptionReviewRequest(
            decision=decision,
            review_notes=review_notes,
            version=version,
        )
        service.review_completion_exception(
            code_norm,
            exception_code,
            req_payload,
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
        )
    except ValidationError as exc:
        return _render_handover_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.errors()[0].get("msg", "Dữ liệu phê duyệt ngoại lệ chưa hợp lệ."),
            http_status=status.HTTP_400_BAD_REQUEST,
            exception_review_form_data=preserved,
        )
    except ConflictError as exc:
        return _render_handover_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_409_CONFLICT,
            exception_review_form_data=preserved,
        )
    except EntityNotFoundError as exc:
        return _render_handover_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_404_NOT_FOUND,
            exception_review_form_data=preserved,
        )
    except BusinessRuleViolationError as exc:
        return _render_handover_error(
            request,
            service=service,
            current_user=current_user,
            code_norm=code_norm,
            msg=exc.message,
            http_status=status.HTTP_400_BAD_REQUEST,
            exception_review_form_data=preserved,
        )

    return RedirectResponse(
        url=f"/rentals/{code_norm}?exception_decided=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )


