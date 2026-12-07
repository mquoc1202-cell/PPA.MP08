from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.ai_idp02 import (
    Idp02MetricsResponse,
    IdpValidateInput,
    IdpValidationResponse,
)
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.services.idp02_validation_service import IDP02ValidationService

router = APIRouter(prefix="/ai/idp-02", tags=["AI IDP-02 Document Validation"])

_ALL_ROLES = [
    UserRole.SAL.value,
    UserRole.DSP.value,
    UserRole.WHS.value,
    UserRole.FIN.value,
    UserRole.MGR.value,
    UserRole.ADM.value,
]


@router.post(
    "/jobs/{job_id}/validate",
    response_model=ApiResponse[IdpValidationResponse],
    summary="Đối chiếu tính đầy đủ & nhất quán chứng từ với hồ sơ gốc (IDP-02)",
)
def validate_idp_job_api(
    job_id: int,
    payload: IdpValidateInput,
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    res = IDP02ValidationService(db).validate_job(
        job_id=job_id,
        payload=payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
    )
    return ApiResponse(success=True, data=res, error=None, meta={})


@router.get(
    "/metrics",
    response_model=ApiResponse[Idp02MetricsResponse],
    summary="Thống kê đối chiếu chứng từ IDP-02 (MGR / ADM)",
)
def get_idp02_metrics_api(
    current_user: UserSession = Depends(
        require_role([UserRole.MGR.value, UserRole.ADM.value])
    ),
    db: Session = Depends(get_db),
):
    res = IDP02ValidationService(db).get_metrics(actor_role=current_user.role)
    return ApiResponse(success=True, data=res, error=None, meta={})
