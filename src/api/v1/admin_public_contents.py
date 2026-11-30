from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.cms_content import (
    CmsContentCreateRequest,
    CmsContentDetail,
    CmsContentPreview,
    CmsContentStatusRequest,
    CmsContentSummary,
    CmsContentUpdateRequest,
)
from src.schemas.common import ApiResponse
from src.services.cms_content_service import CmsContentService

router = APIRouter(prefix="/admin/public-contents", tags=["CMS Public Contents API (PUB-05)"])


def _get_cms_service(db: Session = Depends(get_db)) -> CmsContentService:
    return CmsContentService(db)


@router.get(
    "",
    response_model=ApiResponse[List[CmsContentSummary]],
    summary="Danh sách nội dung website CMS (ADM only)",
)
def list_cms_contents_api(
    page_type: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
    service: CmsContentService = Depends(_get_cms_service),
):
    items, total = service.list_contents(
        page_type=page_type,
        status=status_filter,
        search=search,
        page=page,
        page_size=page_size,
    )
    return ApiResponse[List[CmsContentSummary]](
        success=True,
        data=items,
        error=None,
        meta={"page": page, "page_size": page_size, "total_items": total},
    )


@router.post(
    "",
    response_model=ApiResponse[CmsContentDetail],
    status_code=status.HTTP_201_CREATED,
    summary="Tạo mới nội dung website công khai (ADM only)",
)
def create_cms_content_api(
    payload: CmsContentCreateRequest,
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
    service: CmsContentService = Depends(_get_cms_service),
):
    detail = service.create_content(
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
    )
    return ApiResponse[CmsContentDetail](success=True, data=detail, error=None)


@router.get(
    "/{content_id}",
    response_model=ApiResponse[CmsContentDetail],
    summary="Chi tiết nội dung & lịch sử cập nhật BR-17 (ADM only)",
)
def get_cms_content_detail_api(
    content_id: int,
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
    service: CmsContentService = Depends(_get_cms_service),
):
    detail = service.get_content_detail(content_id)
    return ApiResponse[CmsContentDetail](success=True, data=detail, error=None)


@router.put(
    "/{content_id}",
    response_model=ApiResponse[CmsContentDetail],
    summary="Cập nhật nội dung website & kiểm tra rào chắn dịch vụ/liên hệ (ADM only)",
)
def update_cms_content_api(
    content_id: int,
    payload: CmsContentUpdateRequest,
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
    service: CmsContentService = Depends(_get_cms_service),
):
    detail = service.update_content(
        content_id,
        payload,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
    )
    return ApiResponse[CmsContentDetail](success=True, data=detail, error=None)


@router.patch(
    "/{content_id}/status",
    response_model=ApiResponse[CmsContentDetail],
    summary="Chuyển đổi trạng thái DRAFT / PUBLISHED / HIDDEN (ADM only)",
)
def change_cms_content_status_api(
    content_id: int,
    payload: CmsContentStatusRequest,
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
    service: CmsContentService = Depends(_get_cms_service),
):
    detail = service.change_status(
        content_id,
        payload.status,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        reason=payload.reason,
    )
    return ApiResponse[CmsContentDetail](success=True, data=detail, error=None)


@router.get(
    "/{content_id}/preview",
    response_model=ApiResponse[CmsContentPreview],
    summary="Xem trước dữ liệu công khai đã làm sạch XSS cho ADM",
)
def preview_cms_content_api(
    content_id: int,
    current_user: UserSession = Depends(require_role([UserRole.ADM.value])),
    service: CmsContentService = Depends(_get_cms_service),
):
    preview = service.get_preview(content_id)
    return ApiResponse[CmsContentPreview](success=True, data=preview, error=None)
