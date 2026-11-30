from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import apply_no_cache_headers, require_role
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.schemas.order_surcharge import OrderSurchargeItem, SurchargeDecisionRequest
from src.services.surcharge_service import SurchargeService

router = APIRouter(prefix="/sales", tags=["Order Surcharges API (SAL-08)"])
_READ_ROLES = [
    UserRole.MGR.value,
    UserRole.SAL.value,
    UserRole.FIN.value,
    UserRole.DSP.value,
    UserRole.WHS.value,
]
_PROPOSE_ROLES = [UserRole.SAL.value, UserRole.DSP.value, UserRole.WHS.value]


def _get_surcharge_service(db: Session = Depends(get_db)) -> SurchargeService:
    return SurchargeService(db)


@router.get(
    "/surcharges",
    response_model=ApiResponse[List[OrderSurchargeItem]],
    summary="Danh sách đề nghị phụ phí lọc theo trạng thái, loại dịch vụ và mã đơn (SAL-08)",
)
def list_surcharges_api(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    service_type: Optional[str] = Query(default=None),
    order_code: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=100),
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: SurchargeService = Depends(_get_surcharge_service),
):
    items, total = service.list_surcharges(
        status=status_filter,
        service_type=service_type,
        order_code=order_code,
        search=search,
        page=page,
        page_size=page_size,
        actor_role=current_user.role,
    )
    return ApiResponse[List[OrderSurchargeItem]](
        success=True,
        data=items,
        error=None,
        meta={"page": page, "page_size": page_size, "total_items": total},
    )


@router.post(
    "/orders/{order_code}/surcharges",
    response_model=ApiResponse[OrderSurchargeItem],
    status_code=status.HTTP_201_CREATED,
    summary="Đề nghị phụ phí PENDING kèm bằng chứng NFR-07 (SAL / DSP / WHS đúng phạm vi)",
)
async def create_order_surcharge_api(
    order_code: str,
    reason: str = Form(...),
    amount_vnd: int = Form(...),
    notes: Optional[str] = Form(default=None),
    evidence_file: Optional[UploadFile] = File(default=None),
    current_user: UserSession = Depends(require_role(_PROPOSE_ROLES)),
    service: SurchargeService = Depends(_get_surcharge_service),
):
    file_name: Optional[str] = None
    file_bytes: Optional[bytes] = None
    if evidence_file is not None and (evidence_file.filename or "").strip():
        file_name = evidence_file.filename
        file_bytes = await evidence_file.read()

    item = service.create_surcharge(
        order_code,
        reason=reason,
        amount_vnd=amount_vnd,
        notes=notes,
        evidence_filename=file_name,
        evidence_bytes=file_bytes,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[OrderSurchargeItem](success=True, data=item, error=None)


@router.post(
    "/surcharges/{surcharge_code}/decision",
    response_model=ApiResponse[OrderSurchargeItem],
    summary="MGR chấp nhận (APPROVED) hoặc từ chối (REJECTED) phụ phí PENDING",
)
def review_surcharge_api(
    surcharge_code: str,
    payload: SurchargeDecisionRequest,
    current_user: UserSession = Depends(require_role([UserRole.MGR.value])),
    service: SurchargeService = Depends(_get_surcharge_service),
):
    item = service.review_surcharge(
        surcharge_code,
        decision=payload.decision,
        review_notes=payload.review_notes,
        version=payload.version,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[OrderSurchargeItem](success=True, data=item, error=None)


@router.get(
    "/surcharges/{surcharge_code}/evidence",
    summary="Tải tệp bằng chứng phụ phí an toàn (nosniff + kiểm tra quyền vai trò NFR-01/NFR-07)",
)
def download_surcharge_evidence_api(
    surcharge_code: str,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: SurchargeService = Depends(_get_surcharge_service),
):
    data, orig_name, mime_type = service.get_evidence_file(surcharge_code, actor_role=current_user.role)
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
