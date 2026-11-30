from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from src.core.database import get_db
from src.core.security import require_role
from src.models.user import UserRole
from src.schemas.auth import UserSession
from src.schemas.common import ApiResponse
from src.schemas.sales_assignment import (
    AssignRequestPayload,
    CommunicationAmendmentCreate,
    CommunicationLogCreate,
    CommunicationLogItem,
    SalesAssigneeOption,
)
from src.schemas.sales_request import (
    AddClarificationRequest,
    AttachCustomerRequest,
    InternalServiceRequestCreate,
    SalesRequestDetail,
    SalesRequestInboxItem,
    TransitionRequestStatusPayload,
    VerifiedTokenReissueRequest,
)
from src.services.sales_assignment_service import SalesAssignmentService
from src.services.sales_intake_service import ServiceRequestIntakeService

router = APIRouter(prefix="/sales/intake", tags=["Sales Request Intake & Assignment API (SAL-02 / SAL-03)"])


def _get_intake_service(db: Session = Depends(get_db)) -> ServiceRequestIntakeService:
    return ServiceRequestIntakeService(db)


def _get_assignment_service(db: Session = Depends(get_db)) -> SalesAssignmentService:
    return SalesAssignmentService(db)


@router.get(
    "/assignees",
    response_model=ApiResponse[List[SalesAssigneeOption]],
    summary="Danh sách nhân sự SAL đang ACTIVE để gán hoặc lọc (SAL + MGR, SAL-03)",
)
def list_active_sal_assignees_api(
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.MGR.value])),
    service: SalesAssignmentService = Depends(_get_assignment_service),
):
    options = service.list_active_sal_assignees()
    return ApiResponse[List[SalesAssigneeOption]](success=True, data=options, error=None)


@router.get(
    "/requests",
    response_model=ApiResponse[List[SalesRequestInboxItem]],
    summary="Hộp yêu cầu WEBSITE & INTERNAL lọc và phân trang (SAL + MGR)",
)
def list_intake_requests_api(
    source: Optional[str] = Query(default=None),
    service_type: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    assigned_user_id: Optional[int] = Query(default=None, ge=1),
    unassigned: bool = Query(default=False),
    search: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=100),
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.MGR.value])),
    service: ServiceRequestIntakeService = Depends(_get_intake_service),
):
    items, total = service.list_inbox(
        source=source,
        service_type=service_type,
        status=status_filter,
        assigned_user_id=assigned_user_id,
        unassigned_only=unassigned,
        search=search,
        page=page,
        page_size=page_size,
    )
    return ApiResponse[List[SalesRequestInboxItem]](
        success=True,
        data=items,
        error=None,
        meta={"page": page, "page_size": page_size, "total_items": total},
    )


@router.post(
    "/requests",
    response_model=ApiResponse[SalesRequestDetail],
    status_code=status.HTTP_201_CREATED,
    summary="Tạo mới yêu cầu dịch vụ nguồn INTERNAL (SAL only)",
)
def create_internal_request_api(
    payload: InternalServiceRequestCreate,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: ServiceRequestIntakeService = Depends(_get_intake_service),
):
    detail = service.create_internal_request(
        payload.model_dump(),
        actor_user_id=current_user.id,
        actor_username=current_user.username,
    )
    return ApiResponse[SalesRequestDetail](success=True, data=detail, error=None)


@router.get(
    "/requests/{request_code}",
    response_model=ApiResponse[SalesRequestDetail],
    summary="Chi tiết yêu cầu dịch vụ, phân công, trao đổi & audit BR-17 (SAL + MGR)",
)
def get_intake_request_detail_api(
    request_code: str,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.MGR.value])),
    service: ServiceRequestIntakeService = Depends(_get_intake_service),
):
    detail = service.get_request_detail(request_code)
    return ApiResponse[SalesRequestDetail](success=True, data=detail, error=None)


@router.post(
    "/requests/{request_code}/assignee",
    response_model=ApiResponse[SalesRequestDetail],
    summary="Gán mới hoặc điều chuyển người phụ trách SAL ACTIVE (SAL only, SAL-03)",
)
def assign_request_assignee_api(
    request_code: str,
    payload: AssignRequestPayload,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: SalesAssignmentService = Depends(_get_assignment_service),
):
    detail = service.assign_request(
        request_code,
        assignee_user_id=payload.assignee_user_id,
        version=payload.version,
        reason=payload.reason,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
    )
    return ApiResponse[SalesRequestDetail](success=True, data=detail, error=None)


@router.get(
    "/requests/{request_code}/communications",
    response_model=ApiResponse[List[CommunicationLogItem]],
    summary="Danh sách nhật ký trao đổi & đính chính bất biến (SAL + MGR, SAL-03)",
)
def list_request_communications_api(
    request_code: str,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value, UserRole.MGR.value])),
    service: SalesAssignmentService = Depends(_get_assignment_service),
):
    items = service.list_communications(request_code)
    return ApiResponse[List[CommunicationLogItem]](success=True, data=items, error=None)


@router.post(
    "/requests/{request_code}/communications",
    response_model=ApiResponse[CommunicationLogItem],
    status_code=status.HTTP_201_CREATED,
    summary="Ghi nhận mới lần trao đổi khách hàng bất biến (SAL only, SAL-03)",
)
def create_request_communication_api(
    request_code: str,
    payload: CommunicationLogCreate,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: SalesAssignmentService = Depends(_get_assignment_service),
):
    item = service.add_communication_log(
        request_code,
        contact_channel=payload.contact_channel,
        content=payload.content,
        actual_contact_at=payload.actual_contact_at,
        next_action=payload.next_action,
        next_follow_up_at=payload.next_follow_up_at,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
    )
    return ApiResponse[CommunicationLogItem](success=True, data=item, error=None)


@router.post(
    "/requests/{request_code}/communications/{log_id}/amendments",
    response_model=ApiResponse[CommunicationLogItem],
    status_code=status.HTTP_201_CREATED,
    summary="Bổ sung bản đính chính gắn với bản ghi trao đổi gốc (SAL only, TPL-SAL-002)",
)
def amend_request_communication_api(
    request_code: str,
    log_id: int,
    payload: CommunicationAmendmentCreate,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: SalesAssignmentService = Depends(_get_assignment_service),
):
    item = service.add_communication_amendment(
        request_code,
        parent_log_id=log_id,
        contact_channel=payload.contact_channel,
        content=payload.content,
        amendment_reason=payload.amendment_reason,
        actual_contact_at=payload.actual_contact_at,
        next_action=payload.next_action,
        next_follow_up_at=payload.next_follow_up_at,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
    )
    return ApiResponse[CommunicationLogItem](success=True, data=item, error=None)


@router.post(
    "/requests/{request_code}/customer",
    response_model=ApiResponse[SalesRequestDetail],
    summary="Đối chiếu và gắn khách hàng ACTIVE vào yêu cầu (SAL only)",
)
def attach_customer_to_request_api(
    request_code: str,
    payload: AttachCustomerRequest,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: ServiceRequestIntakeService = Depends(_get_intake_service),
):
    detail = service.attach_customer(
        request_code,
        customer_id=payload.customer_id,
        version=payload.version,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
    )
    return ApiResponse[SalesRequestDetail](success=True, data=detail, error=None)


@router.post(
    "/requests/{request_code}/clarifications",
    response_model=ApiResponse[SalesRequestDetail],
    summary="Lưu thông tin làm rõ bổ sung không ghi đè gốc WEBSITE (SAL only)",
)
def add_request_clarification_api(
    request_code: str,
    payload: AddClarificationRequest,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: ServiceRequestIntakeService = Depends(_get_intake_service),
):
    detail = service.add_clarification(
        request_code,
        contact_channel=payload.contact_channel,
        summary=payload.summary,
        supplemental_details=payload.supplemental_details,
        version=payload.version,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
    )
    return ApiResponse[SalesRequestDetail](success=True, data=detail, error=None)


@router.patch(
    "/requests/{request_code}/status",
    response_model=ApiResponse[SalesRequestDetail],
    summary="Chuyển trạng thái yêu cầu theo SRS Mục 4.1 (SAL only)",
)
def transition_intake_request_status_api(
    request_code: str,
    payload: TransitionRequestStatusPayload,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: ServiceRequestIntakeService = Depends(_get_intake_service),
):
    detail = service.transition_status(
        request_code,
        target_status=payload.target_status,
        reason=payload.reason,
        version=payload.version,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
    )
    return ApiResponse[SalesRequestDetail](success=True, data=detail, error=None)


@router.post(
    "/requests/{request_code}/token/reissue",
    response_model=ApiResponse[SalesRequestDetail],
    summary="Xác minh thủ công người liên hệ và thu hồi/cấp lại token mới 1 lần (SAL only, NFR-03)",
)
def verified_reissue_request_token_api(
    request_code: str,
    payload: VerifiedTokenReissueRequest,
    current_user: UserSession = Depends(require_role([UserRole.SAL.value])),
    service: ServiceRequestIntakeService = Depends(_get_intake_service),
):
    detail = service.reissue_token_with_verification(
        request_code,
        verification_method=payload.verification_method,
        reason=payload.reason,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
    )
    return ApiResponse[SalesRequestDetail](success=True, data=detail, error=None)
