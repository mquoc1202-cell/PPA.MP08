from datetime import datetime
from typing import List, Literal, Optional
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import BusinessRuleViolationError
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.schemas.rental import (
    AvailableTruckItem,
    RentalAvailabilityQuery,
    RentalCompleteRequest,
    RentalCompletionExceptionCreateRequest,
    RentalCompletionExceptionItem,
    RentalCompletionExceptionReviewRequest,
    RentalDetail,
    RentalHandoverNoteCreateRequest,
    RentalHandoverRequest,
    RentalModifyReservationRequest,
    RentalReleaseReservationRequest,
    RentalReserveRequest,
    RentalReturnNoteCreateRequest,
    RentalReturnRequest,
    RentalSummaryItem,
)
from src.services.rental_reservation_service import (
    RentalReservationService,
    UploadedRentalFile,
)

router = APIRouter(prefix="/rentals", tags=["Vehicle Rental Reservation API (RNT-01)"])
_READ_ROLES = [UserRole.DSP.value, UserRole.SAL.value, UserRole.MGR.value]


def _get_rental_service(db: Session = Depends(get_db)) -> RentalReservationService:
    return RentalReservationService(db)


@router.get(
    "",
    response_model=ApiResponse[List[RentalSummaryItem]],
    summary="Danh sách hồ sơ thuê xe (DSP/SAL/MGR xem; hỗ trợ phân trang, lọc, tìm kiếm theo mã NFR-06)",
)
def list_rentals_api(
    status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=100),
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: RentalReservationService = Depends(_get_rental_service),
):
    items, total = service.list_rentals(
        status=status,
        search=search,
        page=page,
        page_size=page_size,
        actor_role=current_user.role,
    )
    return ApiResponse[List[RentalSummaryItem]](
        success=True,
        data=items,
        error=None,
        meta={"page": page, "page_size": page_size, "total_items": total},
    )


@router.get(
    "/{rental_code}",
    response_model=ApiResponse[RentalDetail],
    summary="Chi tiết hồ sơ thuê xe và trạng thái giữ xe (DSP/SAL/MGR)",
)
def get_rental_detail_api(
    rental_code: str,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: RentalReservationService = Depends(_get_rental_service),
):
    detail = service.get_rental_detail(rental_code, actor_role=current_user.role)
    return ApiResponse[RentalDetail](success=True, data=detail, error=None)


@router.get(
    "/{rental_code}/available-trucks",
    response_model=ApiResponse[List[AvailableTruckItem]],
    summary="DSP tra cứu xe khả dụng thỏa BR-07, BR-08, BR-09 trên nguồn lịch dùng chung",
)
def search_available_trucks_api(
    rental_code: str,
    mode: Literal["reserve", "modify"] = Query(default="reserve"),
    truck_type: Optional[str] = Query(default=None, max_length=50),
    min_capacity_kg: Optional[int] = Query(default=None, ge=1),
    start_time: Optional[datetime] = Query(default=None),
    end_time: Optional[datetime] = Query(default=None),
    current_user: UserSession = Depends(require_role([UserRole.DSP.value])),
    service: RentalReservationService = Depends(_get_rental_service),
):
    trucks = service.search_available_trucks(
        rental_code,
        RentalAvailabilityQuery(
            truck_type=truck_type,
            min_capacity_kg=min_capacity_kg,
            start_time=start_time,
            end_time=end_time,
        ),
        actor_role=current_user.role,
        mode=mode,
    )
    return ApiResponse[List[AvailableTruckItem]](
        success=True,
        data=trucks,
        error=None,
        meta={"total_items": len(trucks)},
    )


@router.post(
    "/{rental_code}/reserve",
    response_model=ApiResponse[RentalDetail],
    summary="DSP giữ 1 xe khả dụng cho đơn thuê xe CONFIRMED (UNASSIGNED -> RESERVED, NFR-05)",
)
def reserve_rental_vehicle_api(
    rental_code: str,
    payload: RentalReserveRequest,
    current_user: UserSession = Depends(require_role([UserRole.DSP.value])),
    service: RentalReservationService = Depends(_get_rental_service),
):
    detail = service.reserve_vehicle(
        rental_code,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[RentalDetail](
        success=True,
        data=detail,
        error=None,
        meta={"idempotent_replay": detail.idempotent_replay},
    )




@router.post(
    "/{rental_code}/modify-reservation",
    response_model=ApiResponse[RentalDetail],
    summary="DSP đổi xe hoặc khung giờ giữ xe trước bàn giao (RESERVED -> RESERVED, NFR-05)",
)
def modify_rental_reservation_api(
    rental_code: str,
    payload: RentalModifyReservationRequest,
    current_user: UserSession = Depends(require_role([UserRole.DSP.value])),
    service: RentalReservationService = Depends(_get_rental_service),
):
    detail = service.modify_reservation(
        rental_code,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[RentalDetail](success=True, data=detail, error=None)


@router.post(
    "/{rental_code}/release-reservation",
    response_model=ApiResponse[RentalDetail],
    summary="DSP bỏ giữ xe đưa hồ sơ về UNASSIGNED (giữ nguyên đơn CONFIRMED; hủy đơn qua SAL-09)",
)
def release_rental_reservation_api(
    rental_code: str,
    payload: RentalReleaseReservationRequest,
    current_user: UserSession = Depends(require_role([UserRole.DSP.value])),
    service: RentalReservationService = Depends(_get_rental_service),
):
    detail = service.release_reservation(
        rental_code,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[RentalDetail](success=True, data=detail, error=None)


@router.post(
    "/{rental_code}/handover",
    response_model=ApiResponse[RentalDetail],
    summary="DSP xác nhận biên bản bàn giao xe (RESERVED -> HANDED_OVER, NFR-05/NFR-07)",
)
async def confirm_rental_handover_api(
    rental_code: str,
    actual_handover_at: datetime = Form(...),
    receiver_name: str = Form(...),
    receiver_phone: Optional[str] = Form(default=None),
    odometer_km: int = Form(...),
    body_condition: str = Form(...),
    fuel_level: str = Form(...),
    accessories: str = Form(...),
    idempotency_key: Optional[str] = Form(default=None),
    identity_verification_required: bool = Form(default=False),
    identity_verification_note: Optional[str] = Form(default=None),
    identity_doc_retention_days: Optional[int] = Form(default=None),
    version: int = Form(...),
    files: List[UploadFile] = File(default=[]),
    identity_files: List[UploadFile] = File(default=[]),
    current_user: UserSession = Depends(require_role([UserRole.DSP.value])),
    service: RentalReservationService = Depends(_get_rental_service),
):
    try:
        payload = RentalHandoverRequest(
            actual_handover_at=actual_handover_at,
            receiver_name=receiver_name,
            receiver_phone=receiver_phone,
            odometer_km=odometer_km,
            body_condition=body_condition,
            fuel_level=fuel_level,
            accessories=accessories,
            idempotency_key=idempotency_key,
            identity_verification_required=identity_verification_required,
            identity_verification_note=identity_verification_note,
            identity_doc_retention_days=identity_doc_retention_days,
            version=version,
        )
    except ValidationError as exc:
        first_err = exc.errors()[0].get("msg", "Dữ liệu biên bản bàn giao chưa hợp lệ.")
        raise BusinessRuleViolationError(first_err) from exc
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

    detail = service.confirm_handover(
        rental_code,
        payload,
        uploaded,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[RentalDetail](
        success=True,
        data=detail,
        error=None,
        meta={"idempotent_replay": detail.idempotent_replay},
    )




@router.post(
    "/{rental_code}/handover-notes",
    response_model=ApiResponse[RentalDetail],
    summary="DSP thêm ghi chú bổ sung nối tiếp vào biên bản bàn giao đã xác nhận (RNT-03)",
)
def add_rental_handover_note_api(
    rental_code: str,
    payload: RentalHandoverNoteCreateRequest,
    current_user: UserSession = Depends(require_role([UserRole.DSP.value])),
    service: RentalReservationService = Depends(_get_rental_service),
):
    detail = service.add_handover_note(
        rental_code,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[RentalDetail](success=True, data=detail, error=None)


@router.get(
    "/{rental_code}/evidence/{evidence_id}/download",
    summary="Tải tệp bằng chứng biên bản bàn giao/nhận lại xe (DSP/SAL/MGR)",
)
def download_rental_evidence_api(
    rental_code: str,
    evidence_id: int,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: RentalReservationService = Depends(_get_rental_service),
):
    full_path, file_name, mime_type = service.get_evidence_download_info(
        rental_code,
        evidence_id,
        actor_role=current_user.role,
    )
    return FileResponse(full_path, filename=file_name, media_type=mime_type)


@router.post(
    "/{rental_code}/return",
    response_model=ApiResponse[RentalDetail],
    summary="DSP đối chiếu và ghi nhận trả xe (HANDED_OVER -> RETURNED, TPL-RNT-001/NFR-05/NFR-07)",
)
async def confirm_rental_return_api(
    rental_code: str,
    actual_return_at: datetime = Form(...),
    return_person_name: str = Form(...),
    return_person_phone: Optional[str] = Form(default=None),
    return_odometer_km: int = Form(...),
    return_body_condition: str = Form(...),
    return_fuel_level: str = Form(...),
    return_accessories: str = Form(...),
    needs_maintenance: bool = Form(default=False),
    maintenance_note: Optional[str] = Form(default=None),
    idempotency_key: Optional[str] = Form(default=None),
    version: int = Form(...),
    files: List[UploadFile] = File(default=[]),
    current_user: UserSession = Depends(require_role([UserRole.DSP.value])),
    service: RentalReservationService = Depends(_get_rental_service),
):
    try:
        payload = RentalReturnRequest(
            actual_return_at=actual_return_at,
            return_person_name=return_person_name,
            return_person_phone=return_person_phone,
            return_odometer_km=return_odometer_km,
            return_body_condition=return_body_condition,
            return_fuel_level=return_fuel_level,
            return_accessories=return_accessories,
            needs_maintenance=needs_maintenance,
            maintenance_note=maintenance_note,
            idempotency_key=idempotency_key,
            version=version,
        )
    except ValidationError as exc:
        first_err = exc.errors()[0].get("msg", "Dữ liệu biên bản trả xe chưa hợp lệ.")
        raise BusinessRuleViolationError(first_err) from exc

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

    detail = service.confirm_return(
        rental_code,
        payload,
        uploaded,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[RentalDetail](
        success=True,
        data=detail,
        error=None,
        meta={"idempotent_replay": detail.idempotent_replay},
    )




@router.post(
    "/{rental_code}/return-notes",
    response_model=ApiResponse[RentalDetail],
    summary="DSP thêm ghi chú bổ sung nối tiếp vào biên bản nhận lại xe (RNT-04)",
)
def add_rental_return_note_api(
    rental_code: str,
    payload: RentalReturnNoteCreateRequest,
    current_user: UserSession = Depends(require_role([UserRole.DSP.value])),
    service: RentalReservationService = Depends(_get_rental_service),
):
    detail = service.add_return_note(
        rental_code,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[RentalDetail](success=True, data=detail, error=None)


@router.post(
    "/{rental_code}/complete",
    response_model=ApiResponse[RentalDetail],
    summary="DSP chốt hoàn tất hồ sơ thuê xe RETURNED -> COMPLETED (RNT-05)",
)
def confirm_rental_completion_api(
    rental_code: str,
    payload: RentalCompleteRequest,
    current_user: UserSession = Depends(require_role([UserRole.DSP.value])),
    service: RentalReservationService = Depends(_get_rental_service),
):
    detail = service.confirm_completion(
        rental_code,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[RentalDetail](
        success=True,
        data=detail,
        error=None,
        meta={"idempotent_replay": detail.idempotent_replay},
    )


@router.post(
    "/{rental_code}/completion-exceptions",
    response_model=ApiResponse[RentalCompletionExceptionItem],
    status_code=201,
    summary="DSP/SAL lập chứng từ bổ sung ngoại lệ sau khi hồ sơ đã COMPLETED (RNT-05)",
)
async def create_completion_exception_api(
    rental_code: str,
    category: str = Form(...),
    title: str = Form(...),
    description: str = Form(...),
    proposed_resolution: str = Form(...),
    reference_amount_vnd: Optional[int] = Form(default=None),
    idempotency_key: Optional[str] = Form(default=None),
    evidence_file: Optional[UploadFile] = File(default=None),
    current_user: UserSession = Depends(require_role([UserRole.DSP.value, UserRole.SAL.value])),
    service: RentalReservationService = Depends(_get_rental_service),
):
    try:
        payload = RentalCompletionExceptionCreateRequest(
            category=category,
            title=title,
            description=description,
            proposed_resolution=proposed_resolution,
            reference_amount_vnd=reference_amount_vnd,
            idempotency_key=idempotency_key,
        )
    except ValidationError as exc:
        first_err = exc.errors()[0].get("msg", "Dữ liệu chứng từ bổ sung ngoại lệ chưa hợp lệ.")
        raise BusinessRuleViolationError(first_err) from exc

    uploaded: Optional[UploadedRentalFile] = None
    if evidence_file is not None and (evidence_file.filename or "").strip():
        uploaded = UploadedRentalFile(
            filename=evidence_file.filename or "",
            content=await evidence_file.read(),
            content_type=evidence_file.content_type,
            is_identity_copy=False,
        )

    item = service.create_completion_exception(
        rental_code,
        payload,
        evidence_file=uploaded,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[RentalCompletionExceptionItem](success=True, data=item, error=None)


@router.post(
    "/{rental_code}/completion-exceptions/{exception_code}/decision",
    response_model=ApiResponse[RentalCompletionExceptionItem],
    summary="Quản lý (MGR) phê duyệt hoặc từ chối chứng từ bổ sung ngoại lệ (RNT-05)",
)
def review_completion_exception_api(
    rental_code: str,
    exception_code: str,
    payload: RentalCompletionExceptionReviewRequest,
    current_user: UserSession = Depends(require_role([UserRole.MGR.value])),
    service: RentalReservationService = Depends(_get_rental_service),
):
    item = service.review_completion_exception(
        rental_code,
        exception_code,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[RentalCompletionExceptionItem](success=True, data=item, error=None)


@router.get(
    "/{rental_code}/completion-exceptions/{exception_code}/evidence",
    summary="Tải tệp bằng chứng của chứng từ bổ sung ngoại lệ (DSP/SAL/MGR)",
)
def download_completion_exception_evidence_api(
    rental_code: str,
    exception_code: str,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: RentalReservationService = Depends(_get_rental_service),
):
    full_path, file_name, mime_type = service.get_completion_exception_evidence_file(
        rental_code,
        exception_code,
        actor_role=current_user.role,
    )
    return FileResponse(full_path, filename=file_name, media_type=mime_type)

