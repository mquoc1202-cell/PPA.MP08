from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.schemas.lookup_token import (
    SalRequestTokenSummary,
    SalTokenActionRequest,
    SalTokenReissueResponse,
)
from src.services.lookup_token_service import LookupTokenService

router = APIRouter(prefix="/sales/requests", tags=["Sales Lookup Token Management (PUB-03)"])


def _get_token_service(db: Session = Depends(get_db)) -> LookupTokenService:
    return LookupTokenService(db)


@router.get(
    "/{request_code}/token",
    response_model=ApiResponse[SalRequestTokenSummary],
    summary="Xem trạng thái & lịch sử token tra cứu (chỉ SAL)",
)
def get_request_token_status(
    request_code: str,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: LookupTokenService = Depends(_get_token_service),
):
    summary = service.get_sal_token_status(request_code)
    return ApiResponse(success=True, data=summary, error=None, meta={})


@router.post(
    "/{request_code}/token/reissue",
    response_model=ApiResponse[SalTokenReissueResponse],
    summary="Thu hồi token cũ và cấp lại token 128-bit+ mới sau xác minh thủ công (chỉ SAL)",
)
def reissue_request_token(
    request_code: str,
    payload: SalTokenActionRequest,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: LookupTokenService = Depends(_get_token_service),
):
    reissued = service.reissue_token_by_sal(
        request_code=request_code,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        reason=payload.reason,
    )
    return ApiResponse(success=True, data=reissued, error=None, meta={})


@router.post(
    "/{request_code}/token/revoke",
    response_model=ApiResponse[SalRequestTokenSummary],
    summary="Thu hồi token tra cứu đang hoạt động sau xác minh thủ công (chỉ SAL)",
)
def revoke_request_token(
    request_code: str,
    payload: SalTokenActionRequest,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: LookupTokenService = Depends(_get_token_service),
):
    summary = service.revoke_token_by_sal(
        request_code=request_code,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        reason=payload.reason,
    )
    return ApiResponse(success=True, data=summary, error=None, meta={})
