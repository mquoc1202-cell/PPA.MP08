from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.ai_sri01 import (
    AIInteractionLogListResponse,
    NormalizationResultItem,
    NormalizationReviewInput,
    NormalizeRequestInput,
)
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.services.sri01_normalization_service import SRI01NormalizationService

router = APIRouter(prefix="/ai", tags=["AI Foundation & SRI-01"])


@router.post(
    "/sri-01/requests/{request_code}/normalize",
    response_model=ApiResponse[NormalizationResultItem],
    summary="Chuẩn hóa nội dung yêu cầu tiếng Việt (SRI-01)",
)
def normalize_service_request_api(
    request_code: str,
    payload: Optional[NormalizeRequestInput] = None,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    db: Session = Depends(get_db),
):
    svc = SRI01NormalizationService(db)
    result = svc.normalize_request(
        request_code,
        source_text=payload.source_text if payload else None,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse(success=True, data=result, error=None, meta={})


@router.post(
    "/sri-01/normalizations/{normalization_id}/review",
    response_model=ApiResponse[NormalizationResultItem],
    summary="Rà soát A1 (Chấp nhận / Sửa / Từ chối) kết quả SRI-01",
)
def review_normalization_api(
    normalization_id: int,
    payload: NormalizationReviewInput,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    db: Session = Depends(get_db),
):
    svc = SRI01NormalizationService(db)
    result = svc.review_normalization(
        normalization_id,
        decision=payload.decision,
        final_text=payload.final_text,
        review_note=payload.review_note,
        version=payload.version,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse(success=True, data=result, error=None, meta={})


@router.get(
    "/logs",
    response_model=ApiResponse[AIInteractionLogListResponse],
    summary="Tra cứu nhật ký tương tác AI Foundation (MGR / ADM)",
)
def list_ai_interaction_logs_api(
    use_case_code: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    entity_code: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: UserSession = Depends(require_role([UserRole.MGR.value, UserRole.ADM.value])),
    db: Session = Depends(get_db),
):
    svc = SRI01NormalizationService(db)
    items, total = svc.list_ai_logs(
        actor_role=current_user.role,
        use_case_code=use_case_code,
        status=status,
        entity_code=entity_code,
        page=page,
        page_size=page_size,
    )
    return ApiResponse(
        success=True,
        data=AIInteractionLogListResponse(
            items=items, total=total, page=page, page_size=page_size
        ),
        error=None,
        meta={"total": total},
    )
