from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.ai_oka04 import ContextNextStepRequest, ContextNextStepResponse
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.services.oka04_context_service import OKA04ContextService

router = APIRouter(prefix="/ai/oka-04", tags=["AI OKA-04 Context Assistant"])

_ALL_ROLES = [
    UserRole.SAL.value,
    UserRole.DSP.value,
    UserRole.WHS.value,
    UserRole.FIN.value,
    UserRole.MGR.value,
    UserRole.ADM.value,
]


@router.post(
    "/next-step",
    response_model=ApiResponse[ContextNextStepResponse],
    summary="Hỏi bước tiếp theo hợp lệ theo ngữ cảnh hồ sơ (OKA-04)",
)
def get_context_next_step_api(
    payload: ContextNextStepRequest,
    current_user: UserSession = Depends(require_role(_ALL_ROLES)),
    db: Session = Depends(get_db),
):
    res = OKA04ContextService(db).get_next_steps(
        payload=payload,
        user_id=current_user.id,
        username=current_user.username,
        user_role=current_user.role,
    )
    return ApiResponse(success=True, data=res, error=None, meta={})
