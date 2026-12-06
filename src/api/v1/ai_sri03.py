from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.ai_sri03 import (
    ClassificationMetricsResponse,
    ClassificationResultItem,
    ClassificationReviewInput,
    ClassifyRequestInput,
)
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.services.sri03_classification_service import SRI03ClassificationService

router = APIRouter(prefix="/ai/sri-03", tags=["AI SRI-03 Classification"])


@router.post(
    "/requests/{request_code}/classify",
    response_model=ApiResponse[ClassificationResultItem],
    summary="Phân loại dịch vụ, ý định và mức ưu tiên (SRI-03)",
)
def classify_service_request_api(
    request_code: str,
    payload: Optional[ClassifyRequestInput] = None,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    db: Session = Depends(get_db),
):
    res = SRI03ClassificationService(db).classify_request(
        request_code,
        source_text=payload.source_text if payload else None,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse(success=True, data=res, error=None, meta={})


@router.post(
    "/classifications/{classification_id}/review",
    response_model=ApiResponse[ClassificationResultItem],
    summary="Xác nhận A1 / Chỉnh sửa / Từ chối nhãn phân loại (SRI-03)",
)
def review_classification_api(
    classification_id: int,
    payload: ClassificationReviewInput,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    db: Session = Depends(get_db),
):
    res = SRI03ClassificationService(db).review_classification(
        classification_id,
        decision=payload.decision,
        final_service_type=payload.final_service_type,
        final_intent=payload.final_intent,
        final_priority=payload.final_priority,
        review_note=payload.review_note,
        version=payload.version,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse(success=True, data=res, error=None, meta={})


@router.get(
    "/metrics",
    response_model=ApiResponse[ClassificationMetricsResponse],
    summary="Thống kê phân bố nhãn & tỷ lệ false alarm SRI-03 (MGR / ADM)",
)
def get_sri03_metrics_api(
    current_user: UserSession = Depends(require_role([UserRole.MGR.value, UserRole.ADM.value])),
    db: Session = Depends(get_db),
):
    res = SRI03ClassificationService(db).get_metrics(actor_role=current_user.role)
    return ApiResponse(success=True, data=res, error=None, meta={})
