from datetime import datetime, timezone
import os
import secrets
from typing import List, Optional, Tuple
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.core.logging import get_logger
from src.core.security import PermissionDeniedError
from src.models.order_surcharge import ServiceOrderSurcharge, SurchargeStatus
from src.models.public_content import PublicServiceCode
from src.models.service_order import ServiceOrder, ServiceOrderAuditAction, ServiceOrderStatus
from src.models.user import UserRole
from src.repositories.order_surcharge_repo import SurchargeRepository
from src.repositories.service_order_repo import ServiceOrderRepository
from src.schemas.order_surcharge import OrderSurchargeItem
from src.services.customer_service import ConcurrencyConflictError
from src.services.quote_service import QuoteService
from src.services.service_request_service import ServiceRequestService

logger = get_logger("surcharge_service")

_ALLOWED_PROPOSE_BY_ROLE = {
    UserRole.SAL.value: {
        PublicServiceCode.FREIGHT.value,
        PublicServiceCode.RENTAL.value,
        PublicServiceCode.WAREHOUSE.value,
    },
    UserRole.DSP.value: {
        PublicServiceCode.FREIGHT.value,
        PublicServiceCode.RENTAL.value,
    },
    UserRole.WHS.value: {
        PublicServiceCode.WAREHOUSE.value,
    },
}

_ALLOWED_READ_BY_ROLE = {
    UserRole.MGR.value: None,
    UserRole.SAL.value: None,
    UserRole.FIN.value: None,
    UserRole.DSP.value: [PublicServiceCode.FREIGHT.value, PublicServiceCode.RENTAL.value],
    UserRole.WHS.value: [PublicServiceCode.WAREHOUSE.value],
}


class SurchargeService:
    """
    Business logic for SAL-08 Order Surcharges:
    - Role-scoped surcharge proposals (SAL / DSP / WHS) with NFR-07 evidence validation
    - MGR-only single-transition approval/rejection with optimistic concurrency protection
    - Completion guard blocking COMPLETED while PENDING surcharges exist
    """

    def __init__(self, db: Session):
        self.db = db
        self.repo = SurchargeRepository(db)
        self.order_repo = ServiceOrderRepository(db)

    @staticmethod
    def _upload_dir() -> str:
        return os.getenv("SURCHARGE_EVIDENCE_UPLOAD_DIR") or settings.SURCHARGE_EVIDENCE_UPLOAD_DIR

    @staticmethod
    def can_role_propose(actor_role: Optional[str], service_type: str) -> bool:
        if actor_role is None:
            return False
        return service_type in _ALLOWED_PROPOSE_BY_ROLE.get(actor_role, set())

    @staticmethod
    def can_role_download_evidence(actor_role: Optional[str], service_type: str) -> bool:
        if actor_role is None:
            return True
        if actor_role not in _ALLOWED_READ_BY_ROLE:
            return False
        allowed_types = _ALLOWED_READ_BY_ROLE[actor_role]
        return allowed_types is None or service_type in allowed_types

    @classmethod
    def _assert_propose_access(cls, actor_role: Optional[str], service_type: str) -> None:
        if actor_role is not None and not cls.can_role_propose(actor_role, service_type):
            raise PermissionDeniedError(
                f"Vai trò '{actor_role}' không có quyền đề nghị phụ phí cho đơn dịch vụ '{service_type}' (NFR-01 / SAL-08)."
            )

    @staticmethod
    def _assert_mgr_review_access(actor_role: Optional[str]) -> None:
        if actor_role is not None and actor_role != UserRole.MGR.value:
            raise PermissionDeniedError(
                "Chỉ Quản lý (MGR) mới có quyền phê duyệt hoặc từ chối phụ phí (SAL-08 / NFR-01)."
            )

    @staticmethod
    def _allowed_service_types_for_read(actor_role: Optional[str]) -> Optional[List[str]]:
        if actor_role is None:
            return None
        if actor_role not in _ALLOWED_READ_BY_ROLE:
            raise PermissionDeniedError("Bạn không có quyền xem thông tin phụ phí đơn dịch vụ (NFR-01).")
        return _ALLOWED_READ_BY_ROLE[actor_role]

    def _generate_surcharge_code(self) -> str:
        date_part = QuoteService._now_hcm().strftime("%Y%m%d")
        for _ in range(10):
            code = f"SUR-{date_part}-{secrets.token_hex(3).upper()}"
            if not self.repo.exists_code(code):
                return code
        return f"SUR-{date_part}-{secrets.token_hex(4).upper()}"

    @classmethod
    def to_item(cls, surcharge: ServiceOrderSurcharge, *, actor_role: Optional[str] = None) -> OrderSurchargeItem:
        order_code = surcharge.service_order.order_code if surcharge.service_order else ""
        return OrderSurchargeItem(
            id=surcharge.id,
            surcharge_code=surcharge.surcharge_code,
            order_code=order_code,
            service_type=surcharge.service_type,
            reason=surcharge.reason,
            amount_vnd=int(surcharge.amount_vnd),
            notes=surcharge.notes,
            status=surcharge.status,
            evidence_original_name=surcharge.evidence_original_name,
            evidence_size_bytes=int(surcharge.evidence_size_bytes),
            requested_by_username=surcharge.requested_by_username,
            requested_by_role=surcharge.requested_by_role,
            requested_at_display=QuoteService._format_hcm(surcharge.requested_at),
            reviewed_by_username=surcharge.reviewed_by_username,
            review_notes=surcharge.review_notes,
            reviewed_at_display=QuoteService._format_hcm(surcharge.reviewed_at) if surcharge.reviewed_at else None,
            version=int(surcharge.version),
            can_review=(
                actor_role == UserRole.MGR.value and surcharge.status == SurchargeStatus.PENDING.value
            ),
            can_download_evidence=cls.can_role_download_evidence(actor_role, surcharge.service_type),
        )

    def assert_no_pending_surcharges_for_order(self, service_order_id: int, order_code: Optional[str] = None) -> None:
        pending_count = self.repo.count_pending_for_order(service_order_id)
        if pending_count > 0:
            label = f" {order_code}" if order_code else ""
            raise BusinessRuleViolationError(
                f"Đơn dịch vụ{label} vẫn còn {pending_count} đề nghị phụ phí ở trạng thái PENDING; "
                "cần Quản lý (MGR) phê duyệt hoặc từ chối hết trước khi hoàn tất đơn (SAL-08)."
            )

    def assert_no_pending_surcharges_for_trip(self, trip_id: int) -> None:
        order = self.db.query(ServiceOrder).filter(ServiceOrder.linked_trip_id == trip_id).first()
        if order is not None:
            self.assert_no_pending_surcharges_for_order(order.id, order.order_code)

    def list_surcharges(
        self,
        *,
        status: Optional[str] = None,
        service_type: Optional[str] = None,
        order_code: Optional[str] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 15,
        actor_role: Optional[str] = None,
    ) -> Tuple[List[OrderSurchargeItem], int]:
        allowed_types = self._allowed_service_types_for_read(actor_role)
        rows, total = self.repo.list_paginated(
            status=status,
            service_type=service_type,
            allowed_service_types=allowed_types,
            order_code=order_code,
            search=search,
            page=page,
            page_size=page_size,
        )
        return [self.to_item(r, actor_role=actor_role) for r in rows], total

    def create_surcharge(
        self,
        order_code: str,
        *,
        reason: str,
        amount_vnd: int,
        notes: Optional[str] = None,
        evidence_filename: Optional[str],
        evidence_bytes: Optional[bytes],
        actor_user_id: Optional[int] = None,
        actor_username: str = "system",
        actor_role: Optional[str] = None,
    ) -> OrderSurchargeItem:
        code_norm = (order_code or "").strip().upper()
        order = self.order_repo.get_by_order_code(code_norm)
        if order is None:
            raise EntityNotFoundError(f"Không tìm thấy đơn dịch vụ '{order_code}'.")

        self._assert_propose_access(actor_role, order.service_type)

        from src.services.service_order_service import ServiceOrderService

        live_status, _, _ = ServiceOrderService(self.db)._derive_live_tracking(order)
        if live_status in {ServiceOrderStatus.COMPLETED.value, ServiceOrderStatus.CANCELLED.value}:
            raise BusinessRuleViolationError(
                f"Đơn dịch vụ '{order.order_code}' đang ở trạng thái kết thúc ({live_status}), "
                "không thể tạo thêm đề nghị phụ phí mới (SAL-08)."
            )

        clean_reason = ServiceRequestService.sanitize_plain_text(reason)
        if len(clean_reason) < 3 or len(clean_reason) > 500:
            raise BusinessRuleViolationError("Lý do phát sinh phụ phí phải từ 3 đến 500 ký tự.")

        if isinstance(amount_vnd, bool) or int(amount_vnd) <= 0:
            raise BusinessRuleViolationError("Số tiền phụ phí phải là số nguyên dương VND (> 0) theo BR-03.")

        clean_notes = ServiceRequestService.sanitize_plain_text(notes) or None
        if clean_notes and len(clean_notes) > 1000:
            raise BusinessRuleViolationError("Ghi chú phụ phí không được vượt quá 1000 ký tự.")

        parsed_evidence = QuoteService._validate_evidence_payload(evidence_filename, evidence_bytes)
        if parsed_evidence is None:
            raise BusinessRuleViolationError(
                "Bắt buộc đính kèm tệp bằng chứng phát sinh phụ phí hợp lệ (PDF, JPG hoặc PNG ≤ 5 MB) theo NFR-07."
            )

        orig_name, stored_name, mime_type, raw_bytes = parsed_evidence
        surcharge_code = self._generate_surcharge_code()
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        written_path: Optional[str] = None

        try:
            upload_dir = self._upload_dir()
            os.makedirs(upload_dir, exist_ok=True)
            written_path = os.path.join(upload_dir, stored_name)
            with open(written_path, "wb") as fh:
                fh.write(raw_bytes)

            entity = ServiceOrderSurcharge(
                surcharge_code=surcharge_code,
                service_order_id=order.id,
                service_type=order.service_type,
                reason=clean_reason,
                amount_vnd=int(amount_vnd),
                notes=clean_notes,
                status=SurchargeStatus.PENDING.value,
                evidence_original_name=orig_name,
                evidence_stored_name=stored_name,
                evidence_content_type=mime_type,
                evidence_size_bytes=len(raw_bytes),
                requested_by_user_id=actor_user_id,
                requested_by_username=actor_username,
                requested_by_role=actor_role or "SAL",
                requested_at=now_utc,
                version=1,
            )
            self.db.add(entity)
            self.db.flush()

            self.order_repo.add_audit_log(
                service_order_id=order.id,
                action=ServiceOrderAuditAction.SURCHARGE_REQUESTED.value,
                previous_status=live_status,
                new_status=live_status,
                actor_user_id=actor_user_id,
                actor_username=actor_username,
                reason=clean_reason,
                change_summary=(
                    f"Đề nghị phụ phí {surcharge_code} ({QuoteService.format_vnd(int(amount_vnd))}) — trạng thái PENDING."
                ),
            )
            self.db.commit()
            self.db.expire_all()
        except Exception:
            self.db.rollback()
            if written_path and os.path.exists(written_path):
                try:
                    os.remove(written_path)
                except OSError:
                    pass
            raise

        logger.info(
            "User '%s' (%s) proposed surcharge %s on order %s (%s VND)",
            actor_username,
            actor_role,
            surcharge_code,
            order.order_code,
            int(amount_vnd),
        )
        reloaded = self.repo.get_by_code(surcharge_code)
        return self.to_item(reloaded, actor_role=actor_role)

    def review_surcharge(
        self,
        surcharge_code: str,
        *,
        decision: str,
        review_notes: Optional[str] = None,
        version: int,
        actor_user_id: Optional[int] = None,
        actor_username: str = "mgr_system",
        actor_role: Optional[str] = None,
    ) -> OrderSurchargeItem:
        self._assert_mgr_review_access(actor_role)

        clean_decision = (decision or "").strip().upper()
        if clean_decision not in {SurchargeStatus.APPROVED.value, SurchargeStatus.REJECTED.value}:
            raise BusinessRuleViolationError("Quyết định duyệt phụ phí chỉ nhận APPROVED hoặc REJECTED.")

        surcharge = self.repo.get_by_code(surcharge_code)
        if surcharge is None:
            raise EntityNotFoundError(f"Không tìm thấy đề nghị phụ phí '{surcharge_code}'.")

        clean_notes = ServiceRequestService.sanitize_plain_text(review_notes) or None
        if clean_decision == SurchargeStatus.REJECTED.value and (not clean_notes or len(clean_notes) < 3):
            raise BusinessRuleViolationError(
                "Khi từ chối phụ phí (REJECTED) bắt buộc nhập lý do tối thiểu 3 ký tự (BR-17)."
            )
        if clean_notes and len(clean_notes) > 500:
            raise BusinessRuleViolationError("Ghi chú phê duyệt không được vượt quá 500 ký tự.")

        if surcharge.status != SurchargeStatus.PENDING.value:
            raise BusinessRuleViolationError(
                f"Phụ phí '{surcharge.surcharge_code}' đã được xử lý ({surcharge.status}); "
                "không cho phép sửa hoặc duyệt lại (SAL-08 / BR-13)."
            )
        if surcharge.version != version:
            raise ConcurrencyConflictError(
                "Đề nghị phụ phí vừa thay đổi đồng thời bởi người khác. Vui lòng tải lại trước khi xử lý."
            )

        order = surcharge.service_order
        if order and order.status == ServiceOrderStatus.CANCELLED.value:
            raise BusinessRuleViolationError("Đơn dịch vụ đã hủy (CANCELLED), không thể duyệt phụ phí.")

        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        ok = self.repo.review_with_version_lock(
            surcharge_id=surcharge.id,
            expected_version=version,
            decision=clean_decision,
            review_notes=clean_notes,
            reviewer_user_id=actor_user_id,
            reviewer_username=actor_username,
            reviewed_at=now_utc,
        )
        if not ok:
            self.db.rollback()
            raise ConcurrencyConflictError(
                "Xung đột phiên bản hoặc phụ phí vừa được quản lý khác xử lý đồng thời (SAL-08)."
            )

        audit_action = (
            ServiceOrderAuditAction.SURCHARGE_APPROVED.value
            if clean_decision == SurchargeStatus.APPROVED.value
            else ServiceOrderAuditAction.SURCHARGE_REJECTED.value
        )
        current_status = order.status if order else ServiceOrderStatus.CONFIRMED.value
        self.order_repo.add_audit_log(
            service_order_id=surcharge.service_order_id,
            action=audit_action,
            previous_status=current_status,
            new_status=current_status,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            reason=clean_notes,
            change_summary=(
                f"MGR {clean_decision} phụ phí {surcharge.surcharge_code} "
                f"({QuoteService.format_vnd(int(surcharge.amount_vnd))})."
            ),
        )
        self.db.commit()
        self.db.expire_all()

        logger.info(
            "MGR '%s' marked surcharge %s -> %s (%s VND)",
            actor_username,
            surcharge.surcharge_code,
            clean_decision,
            int(surcharge.amount_vnd),
        )
        reloaded = self.repo.get_by_code(surcharge.surcharge_code)
        return self.to_item(reloaded, actor_role=actor_role)

    def get_evidence_file(self, surcharge_code: str, *, actor_role: Optional[str] = None) -> Tuple[bytes, str, str]:
        surcharge = self.repo.get_by_code(surcharge_code)
        if surcharge is None:
            raise EntityNotFoundError(f"Không tìm thấy phụ phí '{surcharge_code}'.")
        if not self.can_role_download_evidence(actor_role, surcharge.service_type):
            raise PermissionDeniedError(
                f"Vai trò '{actor_role}' không có quyền tải tệp bằng chứng phụ phí đơn '{surcharge.service_type}' (NFR-01)."
            )

        safe_stored = os.path.basename(surcharge.evidence_stored_name)
        full_path = os.path.join(self._upload_dir(), safe_stored)
        if not os.path.isfile(full_path):
            raise EntityNotFoundError("Không tìm thấy tệp bằng chứng phụ phí trên hệ thống lưu trữ.")

        with open(full_path, "rb") as fh:
            data = fh.read()
        return data, surcharge.evidence_original_name or safe_stored, surcharge.evidence_content_type
