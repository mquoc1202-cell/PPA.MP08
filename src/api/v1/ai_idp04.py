from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.ai_idp04 import (
    Idp04MetricsResponse,
    IdpSaveNoteInput,
    IdpSummarizeInput,
    IdpSummaryResponse,
)
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.services.idp04_summary_service import IDP04SummaryService

router = APIRouter(prefix="/ai/idp-04", tags=["AI IDP-04 Document & Incident Summary"])

_ALL_ROLES = [
    UserRole.SAL.value,
    UserRole.DSP.value,
    UserRole.WHS.value,
    UserRole.FIN.value,
    UserRole.MGR.value,
    UserRole.ADM.value,
]


@router.post(
    "/summarize",
    response_model=ApiResponse[IdpSummaryResponse],
    summary="Tạo bản tóm tắt 5 phần cho chứng từ hoặc sự cố (IDP-04)",
)
def summarize_idp_api(
    payload: IdpSummarizeInput,
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    res = IDP04SummaryService(db).summarize(
        payload=payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse(success=True, data=res, error=None, meta={})


@router.post(
    "/summaries/{summary_id}/save-note",
    response_model=ApiResponse[IdpSummaryResponse],
    summary="Sửa và lưu tóm tắt thành ghi chú nội bộ (IDP-04)",
)
def save_idp_summary_note_api(
    summary_id: int,
    payload: IdpSaveNoteInput,
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    res = IDP04SummaryService(db).save_internal_note(
        summary_id=summary_id,
        payload=payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse(success=True, data=res, error=None, meta={})


@router.get(
    "/metrics",
    response_model=ApiResponse[Idp04MetricsResponse],
    summary="Thống kê tóm tắt IDP-04 (MGR / ADM)",
)
def get_idp04_metrics_api(
    current_user: UserSession = Depends(
        require_role([UserRole.MGR.value, UserRole.ADM.value])
    ),
    db: Session = Depends(get_db),
):
    res = IDP04SummaryService(db).get_metrics(actor_role=current_user.role)
    return ApiResponse(success=True, data=res, error=None, meta={})
