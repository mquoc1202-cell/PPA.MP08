from datetime import datetime, timedelta, timezone
from typing import List, Optional
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.core.logging import get_logger
from src.models.service_request import ServiceRequest, ServiceRequestStatus
from src.models.service_request_assignment import (
    AssignmentAuditAction,
    ServiceRequestAssignmentLog,
)
from src.models.service_request_communication import (
    CommunicationEntryType,
    ServiceRequestCommunicationLog,
)
from src.models.user import UserRole
from src.repositories.service_request_assignment_repo import ServiceRequestAssignmentRepository
from src.repositories.service_request_repo import ServiceRequestRepository
from src.repositories.user_repo import UserRepository
from src.schemas.sales_assignment import (
    AssignmentLogItem,
    CommunicationLogItem,
    SalesAssigneeOption,
)
from src.services.customer_service import ConcurrencyConflictError
from src.services.service_request_service import ServiceRequestService

logger = get_logger("sales_assignment_service")
HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
FUTURE_GRACE_SECONDS = 60


class SalesAssignmentService:
    """
    Business logic for SAL-03:
    - Assigning and reassigning requests exclusively to ACTIVE SAL users with BR-17 audit trail.
    - Append-only customer communication logs with actual_contact_at validation (SRS Sec 5).
    - Immutable log protection with linked AMENDMENT entries (TPL-SAL-002 / BR-16).
    """

    def __init__(self, db: Session):
        self.db = db
        self.req_repo = ServiceRequestRepository(db)
        self.user_repo = UserRepository(db)
        self.assign_repo = ServiceRequestAssignmentRepository(db)

    @staticmethod
    def _to_utc(dt: datetime) -> datetime:
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)

    @classmethod
    def format_hcm(cls, dt: Optional[datetime]) -> str:
        if dt is None:
            return ""
        local_dt = cls._to_utc(dt).astimezone(HCM_TZ)
        return f"{local_dt.strftime('%d/%m/%Y %H:%M')} (Asia/Ho_Chi_Minh)"

    @classmethod
    def to_communication_item(cls, row: ServiceRequestCommunicationLog) -> CommunicationLogItem:
        return CommunicationLogItem(
            id=row.id,
            entry_type=row.entry_type,
            parent_log_id=row.parent_log_id,
            contact_channel=row.contact_channel,
            content=row.content,
            actual_contact_at_display=cls.format_hcm(row.actual_contact_at),
            recorded_at_display=cls.format_hcm(row.created_at),
            next_action=row.next_action,
            next_follow_up_at_display=cls.format_hcm(row.next_follow_up_at) if row.next_follow_up_at else None,
            amendment_reason=row.amendment_reason,
            actor_username=row.actor_username,
        )

    @classmethod
    def to_assignment_item(cls, row: ServiceRequestAssignmentLog) -> AssignmentLogItem:
        return AssignmentLogItem(
            id=row.id,
            action=row.action,
            previous_assignee_username=row.previous_assignee_username,
            new_assignee_username=row.new_assignee_username,
            reason=row.reason,
            actor_username=row.actor_username,
            created_at_display=cls.format_hcm(row.created_at),
        )

    def _get_or_404(self, request_code: str) -> ServiceRequest:
        code = (request_code or "").strip().upper()
        req = self.req_repo.get_detail_by_code(code)
        if req is None:
            raise EntityNotFoundError(f"Không tìm thấy yêu cầu dịch vụ '{request_code}'.")
        return req

    @staticmethod
    def _assert_request_mutable(req: ServiceRequest) -> None:
        if req.status in {ServiceRequestStatus.CONFIRMED.value, ServiceRequestStatus.CLOSED_LOST.value}:
            raise BusinessRuleViolationError(
                f"Yêu cầu '{req.request_code}' đã ở trạng thái kết thúc ({req.status}), không thể thay đổi phân công hoặc ghi trao đổi."
            )

    @staticmethod
    def _parse_datetime_hcm_to_utc_naive(raw_val: Optional[str], field_label: str) -> Optional[datetime]:
        text = (raw_val or "").strip()
        if not text:
            return None
        normalized = text.replace(" ", "T")
        try:
            dt = datetime.fromisoformat(normalized)
        except ValueError as exc:
            raise BusinessRuleViolationError(f"{field_label} không đúng định dạng ngày giờ hợp lệ.") from exc
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=HCM_TZ)
        return dt.astimezone(timezone.utc).replace(tzinfo=None)

    @classmethod
    def _parse_actual_contact_at(
        cls, raw_val: Optional[str], default_dt: Optional[datetime] = None
    ) -> datetime:
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        parsed = cls._parse_datetime_hcm_to_utc_naive(raw_val, "Thời gian liên hệ thực tế")
        if parsed is None:
            return default_dt if default_dt is not None else now_utc
        if parsed > now_utc + timedelta(seconds=FUTURE_GRACE_SECONDS):
            raise BusinessRuleViolationError(
                "Thời gian liên hệ thực tế không được nằm ở tương lai theo múi giờ hệ thống (Asia/Ho_Chi_Minh)."
            )
        return parsed

    def list_active_sal_assignees(self) -> List[SalesAssigneeOption]:
        """List all ACTIVE SAL users ordered by name for assignment and filtering."""
        users = self.user_repo.list_active_by_role(UserRole.SAL.value)
        return [
            SalesAssigneeOption(id=u.id, username=u.username, full_name=u.full_name)
            for u in users
        ]

    def assign_request(
        self,
        request_code: str,
        *,
        assignee_user_id: int,
        version: int,
        reason: Optional[str],
        actor_user_id: int,
        actor_username: str,
    ):
        """
        SAL-03 US1: Assign or reassign request to an ACTIVE SAL user with optimistic locking and BR-17 audit.
        """
        from src.services.sales_intake_service import ServiceRequestIntakeService

        req = self._get_or_404(request_code)
        self._assert_request_mutable(req)

        if req.version != version:
            raise ConcurrencyConflictError(
                "Thông tin phân công vừa bị thay đổi ở phiên làm việc khác. Vui lòng tải lại trang."
            )

        target_user = self.user_repo.get_by_id(assignee_user_id)
        if target_user is None:
            raise EntityNotFoundError(f"Không tìm thấy tài khoản nhân sự ID={assignee_user_id}.")
        if not target_user.is_active:
            raise BusinessRuleViolationError(
                f"Nhân sự '{target_user.username}' đang ngừng hoạt động (INACTIVE), không thể phân công."
            )
        if target_user.role != UserRole.SAL.value:
            raise BusinessRuleViolationError(
                f"Chỉ được phân công cho nhân sự thuộc vai trò Kinh doanh (SAL); tài khoản '{target_user.username}' đang giữ vai trò {target_user.role}."
            )

        if req.assigned_user_id == target_user.id:
            return ServiceRequestIntakeService(self.db).get_request_detail(req.request_code)

        prev_id = req.assigned_user_id
        prev_username = req.assigned_user.username if req.assigned_user else None
        is_reassign = prev_id is not None

        clean_reason = ServiceRequestService.sanitize_plain_text(reason)
        if is_reassign and (len(clean_reason) < 3 or len(clean_reason) > 500):
            raise BusinessRuleViolationError(
                "Khi điều chuyển người phụ trách, vui lòng nhập lý do rõ ràng (3–500 ký tự) theo BR-17."
            )

        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        ok = self.req_repo.update_with_version_lock(
            req.id,
            version,
            {
                "assigned_user_id": target_user.id,
                "updated_at": now_utc,
            },
        )
        if not ok:
            self.db.rollback()
            raise ConcurrencyConflictError(
                "Xung đột phiên bản khi phân công người phụ trách. Vui lòng tải lại yêu cầu."
            )

        action = AssignmentAuditAction.REASSIGNED.value if is_reassign else AssignmentAuditAction.ASSIGNED.value
        self.assign_repo.add_assignment_log(
            service_request_id=req.id,
            action=action,
            previous_assignee_user_id=prev_id,
            previous_assignee_username=prev_username,
            new_assignee_user_id=target_user.id,
            new_assignee_username=target_user.username,
            reason=clean_reason or None,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
        )
        self.db.commit()
        self.db.expire_all()
        logger.info(
            "SAL '%s' %s %s: %s -> %s",
            actor_username,
            action,
            req.request_code,
            prev_username or "UNASSIGNED",
            target_user.username,
        )
        return ServiceRequestIntakeService(self.db).get_request_detail(req.request_code)

    def list_communications(self, request_code: str) -> List[CommunicationLogItem]:
        req = self._get_or_404(request_code)
        ordered = sorted(
            req.communication_logs or [],
            key=lambda r: (self._to_utc(r.actual_contact_at), self._to_utc(r.created_at), r.id),
        )
        return [self.to_communication_item(r) for r in ordered]

    def add_communication_log(
        self,
        request_code: str,
        *,
        contact_channel: str,
        content: str,
        actual_contact_at: Optional[str],
        next_action: Optional[str],
        next_follow_up_at: Optional[str],
        actor_user_id: int,
        actor_username: str,
    ) -> CommunicationLogItem:
        """
        SAL-03 US2: Append an immutable communication log validating actual_contact_at is not in the future.
        """
        req = self._get_or_404(request_code)
        self._assert_request_mutable(req)

        clean_content = ServiceRequestService.sanitize_plain_text(content)
        if len(clean_content) < 3 or len(clean_content) > 2000:
            raise BusinessRuleViolationError("Nội dung trao đổi phải dài từ 3 đến 2000 ký tự.")

        actual_dt = self._parse_actual_contact_at(actual_contact_at)
        clean_next = ServiceRequestService.sanitize_plain_text(next_action) or None
        if clean_next and len(clean_next) > 500:
            raise BusinessRuleViolationError("Việc cần tiếp theo không được vượt quá 500 ký tự.")

        follow_up_dt = self._parse_datetime_hcm_to_utc_naive(next_follow_up_at, "Thời hạn việc cần tiếp theo")
        if follow_up_dt is not None and follow_up_dt < actual_dt:
            raise BusinessRuleViolationError(
                "Thời hạn việc cần tiếp theo phải từ thời điểm liên hệ thực tế trở đi."
            )

        row = self.assign_repo.add_communication_log(
            service_request_id=req.id,
            entry_type=CommunicationEntryType.COMMUNICATION.value,
            parent_log_id=None,
            contact_channel=contact_channel,
            content=clean_content,
            actual_contact_at=actual_dt,
            next_action=clean_next,
            next_follow_up_at=follow_up_dt,
            amendment_reason=None,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
        )
        self.db.commit()
        self.db.refresh(row)
        logger.info("SAL '%s' logged %s communication #%d on %s", actor_username, contact_channel, row.id, req.request_code)
        return self.to_communication_item(row)

    def add_communication_amendment(
        self,
        request_code: str,
        *,
        parent_log_id: int,
        contact_channel: str,
        content: str,
        amendment_reason: str,
        actual_contact_at: Optional[str],
        next_action: Optional[str],
        next_follow_up_at: Optional[str],
        actor_user_id: int,
        actor_username: str,
    ) -> CommunicationLogItem:
        """
        SAL-03 US3: Append an immutable AMENDMENT row linked to parent_log_id without modifying the original entry.
        """
        req = self._get_or_404(request_code)
        self._assert_request_mutable(req)

        parent = self.assign_repo.get_communication_log_by_id(parent_log_id)
        if parent is None:
            raise EntityNotFoundError(f"Không tìm thấy bản ghi trao đổi gốc #{parent_log_id}.")
        if parent.service_request_id != req.id:
            raise BusinessRuleViolationError(
                f"Bản ghi trao đổi #{parent_log_id} không thuộc yêu cầu '{req.request_code}'."
            )

        clean_content = ServiceRequestService.sanitize_plain_text(content)
        if len(clean_content) < 3 or len(clean_content) > 2000:
            raise BusinessRuleViolationError("Nội dung bản đính chính phải dài từ 3 đến 2000 ký tự.")

        clean_reason = ServiceRequestService.sanitize_plain_text(amendment_reason)
        if len(clean_reason) < 3 or len(clean_reason) > 500:
            raise BusinessRuleViolationError("Vui lòng nhập lý do đính chính rõ ràng (3–500 ký tự).")

        actual_dt = self._parse_actual_contact_at(actual_contact_at, default_dt=parent.actual_contact_at)
        clean_next = ServiceRequestService.sanitize_plain_text(next_action) or None
        if clean_next and len(clean_next) > 500:
            raise BusinessRuleViolationError("Việc cần tiếp theo không được vượt quá 500 ký tự.")

        follow_up_dt = self._parse_datetime_hcm_to_utc_naive(next_follow_up_at, "Thời hạn việc cần tiếp theo")
        if follow_up_dt is not None and follow_up_dt < actual_dt:
            raise BusinessRuleViolationError(
                "Thời hạn việc cần tiếp theo phải từ thời điểm thực tế trở đi."
            )

        row = self.assign_repo.add_communication_log(
            service_request_id=req.id,
            entry_type=CommunicationEntryType.AMENDMENT.value,
            parent_log_id=parent.id,
            contact_channel=contact_channel,
            content=clean_content,
            actual_contact_at=actual_dt,
            next_action=clean_next,
            next_follow_up_at=follow_up_dt,
            amendment_reason=clean_reason,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
        )
        self.db.commit()
        self.db.refresh(row)
        logger.info(
            "SAL '%s' appended amendment #%d for log #%d on %s",
            actor_username,
            row.id,
            parent.id,
            req.request_code,
        )
        return self.to_communication_item(row)
