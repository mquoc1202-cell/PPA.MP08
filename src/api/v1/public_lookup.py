from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.exceptions import RateLimitExceededError
from src.schemas.common import ApiResponse
from src.schemas.progress_lookup import PublicLookupRequest, PublicProgressView
from src.services.progress_lookup_service import (
    ProgressLookupService,
    PublicLookupFailedError,
    PublicLookupValidationError,
)

router = APIRouter(prefix="/public/lookup", tags=["Public Progress Lookup API (PUB-04)"])


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@router.post(
    "",
    response_model=ApiResponse[PublicProgressView],
    status_code=status.HTTP_200_OK,
    summary="Tra cứu tiến độ công khai theo mã yêu cầu/mã đơn và token (PUB-04)",
)
def lookup_public_progress_api(
    payload: PublicLookupRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Tra cứu tiến độ xử lý yêu cầu/đơn hàng bằng token bí mật (NFR-03, BR-05, BR-18).
    Không truyền token qua URL; chặn tạm 15 phút sau 10 lần thất bại/IP.
    """
    service = ProgressLookupService(db)
    client_ip = _extract_client_ip(request)
    try:
        view, matched_by = service.lookup_progress(
            lookup_code=payload.lookup_code,
            lookup_token=payload.lookup_token,
            client_ip=client_ip,
        )
        envelope = ApiResponse[PublicProgressView](
            success=True,
            data=view,
            error=None,
            meta={"lookup_matched_by": matched_by},
        )
        return JSONResponse(status_code=status.HTTP_200_OK, content=envelope.model_dump())
    except RateLimitExceededError as exc:
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={
                "success": False,
                "data": None,
                "error": {
                    "code": "LOOKUP_RATE_LIMITED",
                    "message": exc.message,
                },
                "meta": {},
            },
        )
    except PublicLookupValidationError as exc:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "success": False,
                "data": None,
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": exc.message,
                },
                "meta": {},
            },
        )
    except PublicLookupFailedError as exc:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={
                "success": False,
                "data": None,
                "error": {
                    "code": "LOOKUP_NOT_FOUND_OR_INVALID",
                    "message": exc.message,
                },
                "meta": {},
            },
        )
