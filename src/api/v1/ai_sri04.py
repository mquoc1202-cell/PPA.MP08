from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.ai_sri04 import (
    ExtractionMetricsResponse,
    ExtractionResultItem,
    ExtractionReviewInput,
    ExtractRequestInput,
)
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.services.sri04_extraction_service import SRI04ExtractionService

router = APIRouter(prefix="/ai/sri-04", tags=["AI SRI-04 Information Extraction"])


@router.post(
    "/requests/{request_code}/extract",
    response_model=ApiResponse[ExtractionResultItem],
    summary="Trích xuất thông tin nghiệp vụ theo dịch vụ (SRI-04)",
)
def extract_service_request_api(
    request_code: str,
    payload: Optional[ExtractRequestInput] = None,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    db: Session = Depends(get_db),
):
    res = SRI04ExtractionService(db).extract_request(
        request_code,
        source_text=payload.source_text if payload else None,
        service_type_override=payload.service_type if payload else None,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse(success=True, data=res, error=None, meta={})


@router.post(
    "/extractions/{extraction_id}/review",
    response_model=ApiResponse[ExtractionResultItem],
    summary="Xác nhận / Chỉnh sửa từng trường trích xuất SRI-04 (SAL)",
)
def review_extraction_api(
    extraction_id: int,
    payload: ExtractionReviewInput,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    db: Session = Depends(get_db),
):
    res = SRI04ExtractionService(db).review_extraction(
        extraction_id,
        decision=payload.decision,
        field_updates=payload.field_updates,
        review_note=payload.review_note,
        version=payload.version,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse(success=True, data=res, error=None, meta={})


@router.get(
    "/metrics",
    response_model=ApiResponse[ExtractionMetricsResponse],
    summary="Thống kê tỷ lệ xác nhận/chỉnh sửa trường SRI-04 (MGR / ADM)",
)
def get_sri04_metrics_api(
    current_user: UserSession = Depends(require_role([UserRole.MGR.value, UserRole.ADM.value])),
    db: Session = Depends(get_db),
):
    res = SRI04ExtractionService(db).get_metrics(actor_role=current_user.role)
    return ApiResponse(success=True, data=res, error=None, meta={})
