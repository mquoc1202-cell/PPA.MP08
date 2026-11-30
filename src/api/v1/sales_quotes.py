from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import apply_no_cache_headers, require_role
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.schemas.quote import (
    QuoteCreateRequest,
    QuoteDetail,
    QuoteDraftUpdateRequest,
    QuoteIssueRequest,
    QuoteSummaryItem,
)
from src.services.quote_service import QuoteService

router = APIRouter(prefix="/sales/quotes", tags=["Sales Quotations API (SAL-04)"])


def _get_quote_service(db: Session = Depends(get_db)) -> QuoteService:
    return QuoteService(db)


@router.get(
    "",
    response_model=ApiResponse[List[QuoteSummaryItem]],
    summary="Danh sách báo giá lọc và phân trang (SAL + MGR)",
)
def list_quotes_api(
    request_code: Optional[str] = Query(default=None),
    service_type: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=100),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.MGR.value])),
    service: QuoteService = Depends(_get_quote_service),
):
    items, total = service.list_quotes(
        request_code=request_code,
        service_type=service_type,
        status=status_filter,
        search=search,
        page=page,
        page_size=page_size,
    )
    return ApiResponse[List[QuoteSummaryItem]](
        success=True,
        data=items,
        error=None,
        meta={"page": page, "page_size": page_size, "total_items": total},
    )


@router.post(
    "",
    response_model=ApiResponse[QuoteDetail],
    status_code=status.HTTP_201_CREATED,
    summary="Khởi tạo báo giá nháp DRAFT từ yêu cầu hợp lệ (SAL only)",
)
def create_draft_quote_api(
    payload: QuoteCreateRequest,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: QuoteService = Depends(_get_quote_service),
):
    detail = service.create_draft_quote(
        request_code=payload.request_code,
        scope_summary=payload.scope_summary,
        expected_schedule_summary=payload.expected_schedule_summary,
        valid_until=payload.valid_until,
        conditions=payload.conditions,
        internal_notes=payload.internal_notes,
        lines=payload.lines,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
    )
    return ApiResponse[QuoteDetail](success=True, data=detail, error=None)


@router.get(
    "/{quote_code}",
    response_model=ApiResponse[QuoteDetail],
    summary="Chi tiết báo giá, dòng phí VND và trạng thái hiệu lực EXPIRED (SAL + MGR)",
)
def get_quote_detail_api(
    quote_code: str,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.MGR.value])),
    service: QuoteService = Depends(_get_quote_service),
):
    detail = service.get_quote_detail(quote_code)
    return ApiResponse[QuoteDetail](success=True, data=detail, error=None)


@router.put(
    "/{quote_code}",
    response_model=ApiResponse[QuoteDetail],
    summary="Cập nhật báo giá nháp DRAFT với khóa lạc quan (SAL only)",
)
def update_draft_quote_api(
    quote_code: str,
    payload: QuoteDraftUpdateRequest,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: QuoteService = Depends(_get_quote_service),
):
    detail = service.update_draft_quote(
        quote_code,
        version=payload.version,
        scope_summary=payload.scope_summary,
        expected_schedule_summary=payload.expected_schedule_summary,
        valid_until=payload.valid_until,
        conditions=payload.conditions,
        internal_notes=payload.internal_notes,
        lines=payload.lines,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
    )
    return ApiResponse[QuoteDetail](success=True, data=detail, error=None)


@router.post(
    "/{quote_code}/issue",
    response_model=ApiResponse[QuoteDetail],
    summary="Kiểm tra đủ điều kiện và phát hành báo giá DRAFT -> SENT (SAL only)",
)
def issue_quote_api(
    quote_code: str,
    payload: QuoteIssueRequest,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: QuoteService = Depends(_get_quote_service),
):
    detail = service.issue_quote(
        quote_code,
        version=payload.version,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
    )
    return ApiResponse[QuoteDetail](success=True, data=detail, error=None)


@router.get(
    "/{quote_code}/pdf",
    summary="Tải tệp PDF báo giá chuẩn TPL-SAL-001 (SAL + MGR)",
)
def download_quote_pdf_api(
    quote_code: str,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.MGR.value])),
    service: QuoteService = Depends(_get_quote_service),
):
    pdf_bytes, filename = service.render_quote_pdf_bytes(quote_code)
    resp = Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
    apply_no_cache_headers(resp)
    return resp


@router.post(
    "/{quote_code}/revise",
    response_model=ApiResponse[QuoteDetail],
    status_code=status.HTTP_201_CREATED,
    summary="Tạo bản nháp DRAFT phiên bản mới kế thừa từ SENT/REJECTED/EXPIRED (SAL only, SAL-05)",
)
def revise_quote_api(
    quote_code: str,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: QuoteService = Depends(_get_quote_service),
):
    detail = service.revise_quote(
        quote_code,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
    )
    return ApiResponse[QuoteDetail](success=True, data=detail, error=None)


@router.post(
    "/{quote_code}/feedback",
    response_model=ApiResponse[QuoteDetail],
    summary="Ghi nhận phản hồi ACCEPTED/REJECTED kèm nội dung hoặc bằng chứng PDF/JPG/PNG (SAL only, SAL-05)",
)
async def record_quote_feedback_api(
    quote_code: str,
    outcome: str = Form(...),
    contact_channel: str = Form("PHONE"),
    version: int = Form(...),
    actual_feedback_at: Optional[str] = Form(default=None),
    feedback_content: Optional[str] = Form(default=None),
    evidence_file: Optional[UploadFile] = File(default=None),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: QuoteService = Depends(_get_quote_service),
):
    file_name: Optional[str] = None
    file_bytes: Optional[bytes] = None
    if evidence_file is not None and (evidence_file.filename or "").strip():
        file_name = evidence_file.filename
        file_bytes = await evidence_file.read()

    detail = service.record_feedback(
        quote_code,
        outcome=outcome,
        contact_channel=contact_channel,
        actual_feedback_at=actual_feedback_at,
        feedback_content=feedback_content,
        version=version,
        evidence_filename=file_name,
        evidence_bytes=file_bytes,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
    )
    return ApiResponse[QuoteDetail](success=True, data=detail, error=None)


@router.get(
    "/{quote_code}/feedback/evidence",
    summary="Tải về tệp bằng chứng phản hồi báo giá (SAL + MGR, NFR-07)",
)
def download_quote_feedback_evidence_api(
    quote_code: str,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.MGR.value])),
    service: QuoteService = Depends(_get_quote_service),
):
    data, orig_name, mime_type = service.get_feedback_evidence_file(quote_code)
    resp = Response(
        content=data,
        media_type=mime_type,
        headers={
            "Content-Disposition": f'attachment; filename="{orig_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
    apply_no_cache_headers(resp)
    return resp
