from typing import Optional

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.ai_idp01 import IdpJobResponse, IdpMetricsResponse, IdpReviewInput
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.services.idp01_service import IDP01Service

router = APIRouter(prefix="/ai/idp-01", tags=["AI IDP-01 Document Extraction"])

_ALL_ROLES = [
    UserRole.SAL.value,
    UserRole.DSP.value,
    UserRole.WHS.value,
    UserRole.FIN.value,
    UserRole.MGR.value,
    UserRole.ADM.value,
]


@router.post(
    "/extract",
    response_model=ApiResponse[IdpJobResponse],
    summary="Tải lên PDF/JPG/PNG, phân loại và trích xuất chứng từ (IDP-01)",
)
async def extract_document_api(
    file: UploadFile = File(...),
    hint_text: Optional[str] = Form(default=None),
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    raw_bytes = await file.read()
    res = IDP01Service(db).upload_and_extract(
        filename=file.filename or "document.pdf",
        file_bytes=raw_bytes,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        hint_text=hint_text,
    )
    return ApiResponse(success=True, data=res, error=None, meta={})


@router.get(
    "/jobs/{job_id}/file",
    summary="Xem tệp chứng từ gốc (IDP-01)",
)
def get_document_file_api(
    job_id: int,
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    path, mime, fname = IDP01Service(db).get_job_file_info(job_id, current_user.role)
    return FileResponse(path=path, media_type=mime, filename=fname)


@router.post(
    "/jobs/{job_id}/retry",
    response_model=ApiResponse[IdpJobResponse],
    summary="Chạy lại job trích xuất lỗi (giới hạn retry <= 3)",
)
def retry_document_job_api(
    job_id: int,
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    res = IDP01Service(db).retry_job(
        job_id=job_id,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse(success=True, data=res, error=None, meta={})


@router.post(
    "/jobs/{job_id}/review",
    response_model=ApiResponse[IdpJobResponse],
    summary="Rà soát, sửa và xác nhận trường trích xuất IDP-01 (lưu lịch sử sửa riêng)",
)
def review_document_job_api(
    job_id: int,
    payload: IdpReviewInput,
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    res = IDP01Service(db).review_job(
        job_id=job_id,
        payload=payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse(success=True, data=res, error=None, meta={})


@router.get(
    "/metrics",
    response_model=ApiResponse[IdpMetricsResponse],
    summary="Thống kê chất lượng trích xuất chứng từ IDP-01 (MGR / ADM)",
)
def get_idp01_metrics_api(
    current_user: UserSession = Depends(
        require_role([UserRole.MGR.value, UserRole.ADM.value])
    ),
    db: Session = Depends(get_db),
):
    res = IDP01Service(db).get_metrics(actor_role=current_user.role)
    return ApiResponse(success=True, data=res, error=None, meta={})
