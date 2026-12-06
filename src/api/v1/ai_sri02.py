from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.ai_sri02 import (
    DuplicateCandidateItem,
    DuplicateCheckResponse,
    DuplicateDecisionInput,
    DuplicateMetricsResponse,
)
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.services.sri02_duplicate_service import SRI02DuplicateService

router = APIRouter(prefix="/ai/sri-02", tags=["AI SRI-02 Duplicate Detection"])


@router.post(
    "/requests/{request_code}/check",
    response_model=ApiResponse[DuplicateCheckResponse],
    summary="Kiểm tra tối đa 5 yêu cầu trùng hoặc liên quan (SRI-02)",
)
def check_duplicate_requests_api(
    request_code: str,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    db: Session = Depends(get_db),
):
    res = SRI02DuplicateService(db).check_duplicates(
        request_code,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse(success=True, data=res, error=None, meta={})


@router.post(
    "/candidates/{candidate_id}/decision",
    response_model=ApiResponse[DuplicateCandidateItem],
    summary="Ghi nhận quyết định xử lý cảnh báo trùng (SRI-02)",
)
def record_duplicate_decision_api(
    candidate_id: int,
    payload: DuplicateDecisionInput,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    db: Session = Depends(get_db),
):
    res = SRI02DuplicateService(db).record_decision(
        candidate_id,
        decision=payload.decision,
        decision_note=payload.decision_note,
        version=payload.version,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse(success=True, data=res, error=None, meta={})


@router.get(
    "/metrics",
    response_model=ApiResponse[DuplicateMetricsResponse],
    summary="Thống kê tỷ lệ cảnh báo bị bỏ qua SRI-02 (MGR / ADM)",
)
def get_sri02_metrics_api(
    current_user: UserSession = Depends(require_role([UserRole.MGR.value, UserRole.ADM.value])),
    db: Session = Depends(get_db),
):
    res = SRI02DuplicateService(db).get_metrics(actor_role=current_user.role)
    return ApiResponse(success=True, data=res, error=None, meta={})
