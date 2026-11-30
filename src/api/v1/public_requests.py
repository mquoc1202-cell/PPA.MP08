from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.schemas.common import ApiResponse
from src.schemas.service_request import (
    PublicServiceRequestCreate,
    PublicServiceRequestReceipt,
)
from src.services.service_request_service import ServiceRequestService

router = APIRouter(prefix="/public/requests", tags=["Public Service Requests API (PUB-02)"])


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@router.post(
    "",
    response_model=ApiResponse[PublicServiceRequestReceipt],
    status_code=status.HTTP_201_CREATED,
    summary="Gửi yêu cầu dịch vụ công khai (PUB-02)",
)
def create_public_service_request(
    payload: PublicServiceRequestCreate,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Tiếp nhận yêu cầu dịch vụ mới từ website công khai (FREIGHT, RENTAL, WAREHOUSE).
    Hỗ trợ idempotency theo submission_key và giới hạn 5 yêu cầu/IP trong 10 phút (NFR-12).
    """
    service = ServiceRequestService(db)
    receipt = service.submit_public_request(
        payload.model_dump(),
        client_ip=_extract_client_ip(request),
    )
    code = status.HTTP_200_OK if receipt.is_duplicate_submission else status.HTTP_201_CREATED
    envelope = ApiResponse[PublicServiceRequestReceipt](
        success=True,
        data=receipt,
        error=None,
        meta={"duplicate": receipt.is_duplicate_submission},
    )
    return JSONResponse(status_code=code, content=envelope.model_dump())
