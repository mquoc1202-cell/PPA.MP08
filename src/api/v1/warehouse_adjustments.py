from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import ValidationError
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.schemas.warehouse_adjustment import (
    AdjustableSourceLineOption,
    AdjustmentApproveRequest,
    AdjustmentCreateRequest,
    AdjustmentDetail,
    AdjustmentQueueFilter,
    AdjustmentRejectRequest,
    AdjustmentSummaryItem,
)
from src.services.warehouse_adjustment_service import WarehouseAdjustmentService

router = APIRouter(
    prefix="/warehouse",
    tags=["Warehouse Document Adjustment (WHS-05)"],
)

_READ_ROLES = [
    UserRole.WHS.value,
    UserRole.SAL.value,
    UserRole.MGR.value,
]


def _get_adjustment_service(
    db: Session = Depends(get_db),
) -> WarehouseAdjustmentService:
    return WarehouseAdjustmentService(db)


@router.get(
    "/adjustments",
    response_model=ApiResponse[List[AdjustmentSummaryItem]],
    summary="Tra cứu danh sách & hàng đợi chứng từ điều chỉnh (WHS/MGR/SAL/DSP)",
)
def list_adjustments_queue_api(
    lot_code: Optional[str] = Query(default=None),
    status_param: Optional[str] = Query(default=None, alias="status"),
    adjustment_type: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=50),
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseAdjustmentService = Depends(_get_adjustment_service),
):
    try:
        filters = AdjustmentQueueFilter(
            lot_code=lot_code,
            status=status_param,
            adjustment_type=adjustment_type,
            page=page,
            page_size=page_size,
        )
    except ValidationError as exc:
        msgs = "; ".join(e.get("msg", "Tham số tìm kiếm không hợp lệ.") for e in exc.errors())
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=msgs
        ) from exc

    items, total = service.list_adjustments(filters, actor_role=current_user.role)
    return ApiResponse[List[AdjustmentSummaryItem]](
        success=True,
        data=items,
        error=None,
        meta={
            "total": total,
            "page": filters.page,
            "page_size": filters.page_size,
            "total_pages": service.total_pages(total, filters.page_size),
        },
    )


@router.get(
    "/lots/{lot_code}/adjustments/sources",
    response_model=ApiResponse[List[AdjustableSourceLineOption]],
    summary="Danh sách dòng chứng từ POSTED có thể đề nghị điều chỉnh của lô (WHS)",
)
def list_lot_adjustable_sources_api(
    lot_code: str,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseAdjustmentService = Depends(_get_adjustment_service),
):
    sources = service.list_adjustable_sources(lot_code, actor_role=current_user.role)
    return ApiResponse[List[AdjustableSourceLineOption]](
        success=True,
        data=sources,
        error=None,
        meta={"total": len(sources)},
    )


@router.get(
    "/lots/{lot_code}/adjustments",
    response_model=ApiResponse[List[AdjustmentSummaryItem]],
    summary="Danh sách chứng từ điều chỉnh của một lô kèm pending_count cho WHS-06 (WHS/MGR/SAL/DSP)",
)
def list_lot_adjustments_api(
    lot_code: str,
    status_param: Optional[str] = Query(default=None, alias="status"),
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseAdjustmentService = Depends(_get_adjustment_service),
):
    items, pending_count = service.list_lot_adjustments(
        lot_code, actor_role=current_user.role, status_filter=status_param
    )
    return ApiResponse[List[AdjustmentSummaryItem]](
        success=True,
        data=items,
        error=None,
        meta={"total": len(items), "pending_count": pending_count},
    )


@router.post(
    "/lots/{lot_code}/adjustments",
    response_model=ApiResponse[AdjustmentDetail],
    status_code=201,
    summary="Lập đề nghị chứng từ điều chỉnh PENDING (chỉ WHS)",
)
def create_adjustment_proposal_api(
    lot_code: str,
    payload: AdjustmentCreateRequest,
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseAdjustmentService = Depends(_get_adjustment_service),
):
    detail = service.create_adjustment_proposal(
        lot_code,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[AdjustmentDetail](
        success=True,
        data=detail,
        error=None,
        meta={
            "adjustment_code": detail.adjustment_code,
            "idempotent_replay": detail.idempotent_replay,
        },
    )


@router.get(
    "/adjustments/{adjustment_code}",
    response_model=ApiResponse[AdjustmentDetail],
    summary="Chi tiết đối chiếu chứng từ điều chỉnh (WHS/MGR/SAL/DSP)",
)
def get_adjustment_detail_api(
    adjustment_code: str,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseAdjustmentService = Depends(_get_adjustment_service),
):
    detail = service.get_adjustment_detail(
        adjustment_code, actor_role=current_user.role
    )
    return ApiResponse[AdjustmentDetail](
        success=True,
        data=detail,
        error=None,
    )


@router.post(
    "/adjustments/{adjustment_code}/evidence",
    response_model=ApiResponse[AdjustmentDetail],
    summary="Tải lên tệp bằng chứng PDF/JPG/PNG (<= 5MB) cho đề nghị PENDING (chỉ WHS)",
)
async def upload_adjustment_evidence_api(
    adjustment_code: str,
    version: int = Form(...),
    evidence: UploadFile = File(...),
    current_user: UserSession = Depends(require_role([UserRole.WHS.value])),
    service: WarehouseAdjustmentService = Depends(_get_adjustment_service),
):
    raw_bytes = await evidence.read()
    detail = service.upload_evidence(
        adjustment_code,
        filename=evidence.filename,
        file_bytes=raw_bytes,
        version=version,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[AdjustmentDetail](
        success=True,
        data=detail,
        error=None,
    )


@router.get(
    "/adjustments/{adjustment_code}/evidence",
    summary="Tải xuống tệp bằng chứng điều chỉnh được bảo vệ quyền (WHS/MGR/SAL/DSP)",
)
def download_adjustment_evidence_api(
    adjustment_code: str,
    current_user: UserSession = Depends(require_role(_READ_ROLES)),
    service: WarehouseAdjustmentService = Depends(_get_adjustment_service),
):
    full_path, orig_name, mime_type = service.get_evidence_file(
        adjustment_code, actor_role=current_user.role
    )
    return FileResponse(
        path=full_path,
        media_type=mime_type,
        filename=orig_name,
        content_disposition_type="inline",
    )


@router.post(
    "/adjustments/{adjustment_code}/approve",
    response_model=ApiResponse[AdjustmentDetail],
    summary="Phê duyệt chứng từ điều chỉnh PENDING -> POSTED và cập nhật tồn nguyên tử (chỉ MGR)",
)
def approve_adjustment_api(
    adjustment_code: str,
    payload: AdjustmentApproveRequest,
    current_user: UserSession = Depends(require_role([UserRole.MGR.value])),
    service: WarehouseAdjustmentService = Depends(_get_adjustment_service),
):
    detail = service.approve_adjustment(
        adjustment_code,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[AdjustmentDetail](
        success=True,
        data=detail,
        error=None,
        meta={"idempotent_replay": detail.idempotent_replay},
    )


@router.post(
    "/adjustments/{adjustment_code}/reject",
    response_model=ApiResponse[AdjustmentDetail],
    summary="Từ chối chứng từ điều chỉnh PENDING -> REJECTED với lý do bắt buộc (chỉ MGR)",
)
def reject_adjustment_api(
    adjustment_code: str,
    payload: AdjustmentRejectRequest,
    current_user: UserSession = Depends(require_role([UserRole.MGR.value])),
    service: WarehouseAdjustmentService = Depends(_get_adjustment_service),
):
    detail = service.reject_adjustment(
        adjustment_code,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse[AdjustmentDetail](
        success=True,
        data=detail,
        error=None,
        meta={"idempotent_replay": detail.idempotent_replay},
    )
