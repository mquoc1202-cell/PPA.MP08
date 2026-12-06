from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.ai_oka02 import (
    TemplateDetailResponse,
    TemplateRecommendInput,
    TemplateRecommendResponse,
)
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.services.oka02_template_service import OKA02TemplateService

router = APIRouter(prefix="/ai/oka-02", tags=["AI OKA-02 Template & Guidance"])

_ALL_ROLES = [
    UserRole.SAL.value,
    UserRole.DSP.value,
    UserRole.WHS.value,
    UserRole.FIN.value,
    UserRole.MGR.value,
    UserRole.ADM.value,
]


@router.post(
    "/recommend",
    response_model=ApiResponse[TemplateRecommendResponse],
    summary="Tìm top-3 biểu mẫu ACTIVE & trường cần chuẩn bị theo tình huống (OKA-02)",
)
def recommend_templates_api(
    payload: TemplateRecommendInput,
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    res = OKA02TemplateService(db).recommend_templates(
        situation=payload.situation,
        user_id=current_user.id,
        username=current_user.username,
        user_role=current_user.role,
        top_k=payload.top_k,
    )
    return ApiResponse(success=True, data=res, error=None, meta={})


@router.get(
    "/templates/{doc_id}",
    response_model=ApiResponse[TemplateDetailResponse],
    summary="Mở chi tiết biểu mẫu (cảnh báo nếu SUPERSEDED và liên kết bản ACTIVE)",
)
def get_template_detail_api(
    doc_id: int,
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    res = OKA02TemplateService(db).get_template_detail(
        doc_id=doc_id,
        user_role=current_user.role,
    )
    return ApiResponse(success=True, data=res, error=None, meta={})
