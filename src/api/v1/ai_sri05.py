from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.ai_sri05 import (
    ClarificationDraftResponse,
    ClarificationMetricsResponse,
    ClarificationReviewInput,
    GenerateClarificationInput,
)
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.services.sri05_clarification_service import SRI05ClarificationService

router = APIRouter(prefix="/ai/sri-05", tags=["AI SRI-05 Clarification & Handover"])


@router.post(
    "/requests/{request_code}/generate",
    response_model=ApiResponse[ClarificationDraftResponse],
    summary="Sinh câu hỏi làm rõ và bản tóm tắt bàn giao (SRI-05)",
)
def generate_clarification_api(
    request_code: str,
    payload: Optional[GenerateClarificationInput] = None,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    db: Session = Depends(get_db),
):
    res = SRI05ClarificationService(db).generate_clarification(
        request_code=request_code,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        override_notes=payload.override_notes if payload else None,
    )
    return ApiResponse(success=True, data=res, error=None, meta={})


@router.post(
    "/drafts/{draft_id}/review",
    response_model=ApiResponse[ClarificationDraftResponse],
    summary="Lưu xác nhận / chỉnh sửa câu hỏi & tóm tắt SRI-05 (SAL)",
)
def review_clarification_api(
    draft_id: int,
    payload: ClarificationReviewInput,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    db: Session = Depends(get_db),
):
    res = SRI05ClarificationService(db).review_clarification(
        draft_id=draft_id,
        payload=payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse(success=True, data=res, error=None, meta={})


@router.get(
    "/metrics",
    response_model=ApiResponse[ClarificationMetricsResponse],
    summary="Thống kê chất lượng & điểm hữu ích SRI-05 (MGR / ADM)",
)
def get_sri05_metrics_api(
    current_user: UserSession = Depends(
        require_role([UserRole.MGR.value, UserRole.ADM.value])
    ),
    db: Session = Depends(get_db),
):
    res = SRI05ClarificationService(db).get_metrics(actor_role=current_user.role)
    return ApiResponse(success=True, data=res, error=None, meta={})
