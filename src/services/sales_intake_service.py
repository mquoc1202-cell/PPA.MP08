import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from src.core.exceptions import (
    BusinessRuleViolationError,
    EntityNotFoundError,
)
from src.core.logging import get_logger
from src.models.customer import CustomerStatus
from src.models.public_content import PublicServiceCode
from src.models.service_request import (
    RequestLotLine,
    RequestSource,
    ServiceRequest,
    ServiceRequestStatus,
)
from src.models.service_request_audit import ServiceRequestAuditAction
from src.repositories.lookup_token_repo import LookupTokenRepository
from src.repositories.service_request_audit_repo import ServiceRequestAuditRepository
from src.repositories.service_request_repo import ServiceRequestRepository
from src.schemas.sales_request import (
    SalesRequestAuditItem,
    SalesRequestClarificationItem,
    SalesRequestDetail,
    SalesRequestInboxItem,
)
from src.schemas.service_request import RequestLotLineOutput
from src.services.customer_service import ConcurrencyConflictError, CustomerService
from src.services.lookup_token_service import LookupTokenService
from src.services.sales_assignment_service import SalesAssignmentService
from src.services.service_request_service import (
    ServiceRequestService,
    ServiceRequestValidationError,
)

logger = get_logger("sales_intake_service")
HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

# SRS Section 4.1 State Machine Transitions (SAL-02)
ALLOWED_STATUS_TRANSITIONS: Dict[str, set[str]] = {
    ServiceRequestStatus.NEW.value: {
        ServiceRequestStatus.CLARIFYING.value,
        ServiceRequestStatus.CLOSED_LOST.value,
    },
    ServiceRequestStatus.CLARIFYING.value: {
        ServiceRequestStatus.QUOTING.value,
        ServiceRequestStatus.CLOSED_LOST.value,
    },
    ServiceRequestStatus.QUOTING.value: {
        ServiceRequestStatus.CLARIFYING.value,
        ServiceRequestStatus.CLOSED_LOST.value,
    },
    ServiceRequestStatus.CONFIRMED.value: set(),
    ServiceRequestStatus.CLOSED_LOST.value: set(),
}


class ServiceRequestIntakeService:
    """
    Business logic for SAL-02 Service Request Intake, Clarification, SRS 4.1 Lifecycle,
    Active Customer Attachment, and Verified Token Re-issuance.
    """

    def __init__(self, db: Session):
        self.db = db
        self.repo = ServiceRequestRepository(db)
        self.audit_repo = ServiceRequestAuditRepository(db)
        self.token_repo = LookupTokenRepository(db)
        self.public_req_service = ServiceRequestService(db)
        self.customer_service = CustomerService(db)
        self.token_service = LookupTokenService(db)

    @staticmethod
    def _to_utc(dt: datetime) -> datetime:
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)

    @classmethod
    def _format_hcm(cls, dt: Optional[datetime]) -> str:
        if dt is None:
            return ""
        local_dt = cls._to_utc(dt).astimezone(HCM_TZ)
        return f"{local_dt.strftime('%d/%m/%Y %H:%M')} (Asia/Ho_Chi_Minh)"

    @staticmethod
    def _parse_json_dict(raw_json: Optional[str]) -> Dict[str, Any]:
        if not raw_json:
            return {}
        try:
            parsed = json.loads(raw_json)
            return parsed if isinstance(parsed, dict) else {}
        except (ValueError, TypeError):
            return {}

    @classmethod
    def _sanitize_dict(cls, data: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        if not data or not isinstance(data, dict):
            return {}
        cleaned: Dict[str, Any] = {}
        for k, v in data.items():
            key = ServiceRequestService.sanitize_plain_text(str(k))
            if not key:
                continue
            if isinstance(v, str):
                val = ServiceRequestService.sanitize_plain_text(v)
                if val:
                    cleaned[key] = val
            elif isinstance(v, (int, float, bool)):
                cleaned[key] = v
        return cleaned

    def _compute_effective_details(self, req: ServiceRequest) -> Dict[str, Any]:
        """Combine original submitted details with chronological clarifications without altering original DB JSON."""
        effective = self._parse_json_dict(req.service_details_json)
        sorted_clars = sorted(
            req.clarifications or [],
            key=lambda c: (self._to_utc(c.created_at), c.id),
        )
        for clar in sorted_clars:
            supp = self._parse_json_dict(clar.supplemental_details_json)
            for k, v in supp.items():
                if v is not None and str(v).strip() != "":
                    effective[k] = v
        return effective

    def _validate_effective_completeness(
        self, service_type: str, effective: Dict[str, Any], lot_lines: List[RequestLotLine]
    ) -> None:
        """FR-006: Ensure required service fields are complete before advancing CLARIFYING -> QUOTING."""
        missing: List[str] = []
        if service_type == PublicServiceCode.FREIGHT.value:
            for field, label in [
                ("pickup_location", "điểm lấy hàng"),
                ("dropoff_location", "điểm giao hàng"),
                ("cargo_description", "mô tả hàng hóa"),
                ("expected_pickup_time", "thời gian lấy dự kiến"),
            ]:
                if not str(effective.get(field) or "").strip():
                    missing.append(label)
            weight = effective.get("estimated_weight_kg")
            try:
                if weight is None or float(weight) <= 0:
                    missing.append("khối lượng ước tính (kg > 0)")
            except (TypeError, ValueError):
                missing.append("khối lượng ước tính hợp lệ")
        elif service_type == PublicServiceCode.RENTAL.value:
            for field, label in [
                ("desired_vehicle_type", "loại xe mong muốn"),
                ("expected_start_time", "thời điểm bắt đầu dự kiến"),
                ("expected_end_time", "thời điểm kết thúc dự kiến"),
                ("rental_purpose", "mục đích sử dụng"),
            ]:
                if not str(effective.get(field) or "").strip():
                    missing.append(label)
        elif service_type == PublicServiceCode.WAREHOUSE.value:
            for field, label in [
                ("cargo_description", "tên/mô tả hàng hóa"),
                ("expected_inbound_time", "thời gian nhập kho dự kiến"),
                ("expected_outbound_time", "thời gian xuất kho dự kiến"),
            ]:
                if not str(effective.get(field) or "").strip():
                    missing.append(label)
            if not lot_lines:
                missing.append("ít nhất một dòng số lượng & đơn vị đếm kho")

        if missing:
            raise BusinessRuleViolationError(
                f"Chưa đủ thông tin dịch vụ bắt buộc để chuyển báo giá (QUOTING): thiếu {', '.join(missing)}."
            )

    def _to_inbox_item(self, req: ServiceRequest) -> SalesRequestInboxItem:
        return SalesRequestInboxItem(
            id=req.id,
            request_code=req.request_code,
            source=req.source,
            service_type=req.service_type,
            status=req.status,
            customer_name=req.customer_name,
            contact_name=req.contact_name,
            phone_normalized=req.phone_normalized,
            attached_customer_code=req.customer.customer_code if req.customer else None,
            assigned_username=req.assigned_user.username if req.assigned_user else None,
            created_at_display=self._format_hcm(req.created_at),
        )

    def _to_detail(self, req: ServiceRequest, issued_lookup_token: Optional[str] = None) -> SalesRequestDetail:
        original_details = self._parse_json_dict(req.service_details_json)
        effective_details = self._compute_effective_details(req)
        active_tok = self.token_repo.get_active_by_request_id(req.id)
        latest_tok = self.token_repo.get_latest_by_request_id(req.id)
        if active_tok is not None:
            tok_status = active_tok.status
        elif latest_tok is not None:
            tok_status = latest_tok.status
        else:
            tok_status = "NONE"

        linked_parent_code: Optional[str] = None
        if req.linked_from_request_id:
            parent = self.db.query(ServiceRequest).filter(ServiceRequest.id == req.linked_from_request_id).first()
            linked_parent_code = parent.request_code if parent else None

        clarifications = [
            SalesRequestClarificationItem(
                id=c.id,
                contact_channel=c.contact_channel,
                summary=c.summary,
                supplemental_details=self._parse_json_dict(c.supplemental_details_json),
                actor_username=c.actor_username,
                created_at_display=self._format_hcm(c.created_at),
            )
            for c in (req.clarifications or [])
        ]
        audit_logs = [
            SalesRequestAuditItem(
                id=a.id,
                action=a.action,
                previous_status=a.previous_status,
                new_status=a.new_status,
                actor_username=a.actor_username,
                reason=a.reason,
                change_summary=a.change_summary,
                created_at_display=self._format_hcm(a.created_at),
            )
            for a in (req.audit_logs or [])
        ]
        ordered_comms = sorted(
            req.communication_logs or [],
            key=lambda c: (self._to_utc(c.actual_contact_at), self._to_utc(c.created_at), c.id),
        )
        communication_logs = [SalesAssignmentService.to_communication_item(c) for c in ordered_comms]
        assignment_logs = [SalesAssignmentService.to_assignment_item(a) for a in (req.assignment_logs or [])]
        from src.services.quote_service import QuoteService

        request_quotes = QuoteService(self.db).list_request_versions(req.id)
        lots = [
            RequestLotLineOutput(
                item_description=line.item_description,
                counting_unit=line.counting_unit,
                quantity=line.quantity,
            )
            for line in (req.lot_lines or [])
        ]

        return SalesRequestDetail(
            id=req.id,
            request_code=req.request_code,
            source=req.source,
            service_type=req.service_type,
            status=req.status,
            customer_name=req.customer_name,
            contact_name=req.contact_name,
            phone_normalized=req.phone_normalized,
            attached_customer_code=req.customer.customer_code if req.customer else None,
            assigned_username=req.assigned_user.username if req.assigned_user else None,
            created_at_display=self._format_hcm(req.created_at),
            email=req.email,
            notes=req.notes,
            order_code=req.order_code,
            closed_reason=req.closed_reason,
            linked_from_request_code=linked_parent_code,
            version=req.version,
            original_service_details=original_details,
            effective_service_details=effective_details,
            lot_lines=lots,
            attached_customer_id=req.customer_id,
            attached_customer_name=req.customer.name if req.customer else None,
            attached_customer_status=req.customer.status if req.customer else None,
            assigned_user_id=req.assigned_user_id,
            assigned_full_name=req.assigned_user.full_name if req.assigned_user else None,
            active_token_status=tok_status,
            clarifications=clarifications,
            communication_logs=communication_logs,
            assignment_logs=assignment_logs,
            quotes=request_quotes,
            audit_logs=audit_logs,
            issued_lookup_token=issued_lookup_token,
        )

    def _get_or_404(self, request_code: str) -> ServiceRequest:
        code = (request_code or "").strip().upper()
        req = self.repo.get_detail_by_code(code)
        if req is None:
            raise EntityNotFoundError(f"Không tìm thấy yêu cầu dịch vụ '{request_code}'.")
        return req

    def list_inbox(
        self,
        *,
        source: Optional[str] = None,
        service_type: Optional[str] = None,
        status: Optional[str] = None,
        assigned_user_id: Optional[int] = None,
        unassigned_only: bool = False,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 15,
    ) -> Tuple[List[SalesRequestInboxItem], int]:
        rows, total = self.repo.list_inbox_paginated(
            source=source or None,
            service_type=service_type or None,
            status=status or None,
            assigned_user_id=assigned_user_id,
            unassigned_only=unassigned_only,
            search=search or None,
            page=page,
            page_size=page_size,
        )
        return [self._to_inbox_item(r) for r in rows], total

    def get_request_detail(self, request_code: str, issued_lookup_token: Optional[str] = None) -> SalesRequestDetail:
        req = self._get_or_404(request_code)
        return self._to_detail(req, issued_lookup_token=issued_lookup_token)

    def create_internal_request(
        self,
        raw_data: Dict[str, Any],
        *,
        actor_user_id: int,
        actor_username: str,
    ) -> SalesRequestDetail:
        """
        SAL-02 US1: Create an INTERNAL service request applying identical PUB-02 validations (BR-02/BR-10/NFR-12).
        Optionally links an ACTIVE Customer and issues a 192-bit lookup token once.
        """
        prepared_input = dict(raw_data)
        prepared_input["consent_accepted"] = True
        if not str(prepared_input.get("submission_key") or "").strip():
            prepared_input["submission_key"] = self.public_req_service.generate_submission_key()

        customer_id = prepared_input.get("customer_id")
        if customer_id is not None:
            self.customer_service.assert_customer_active_for_order(int(customer_id))

        linked_from_id = prepared_input.get("linked_from_request_id")
        if linked_from_id is not None:
            parent_row = self.db.query(ServiceRequest).filter(ServiceRequest.id == int(linked_from_id)).first()
            if parent_row is None:
                raise BusinessRuleViolationError("Không tìm thấy yêu cầu gốc được liên kết (BR-02).")

        common, service_details, lot_lines = self.public_req_service._validate_and_prepare(prepared_input)

        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        entity = ServiceRequest(
            request_code=self.public_req_service._generate_request_code(),
            service_type=common["service_type"],
            source=RequestSource.INTERNAL.value,
            status=ServiceRequestStatus.NEW.value,
            customer_name=common["customer_name"],
            contact_name=common["contact_name"],
            phone_raw=common["phone_raw"],
            phone_normalized=common["phone_normalized"],
            email=common["email"],
            notes=common["notes"],
            consent_accepted=True,
            consent_at=now_utc,
            submission_key=common["submission_key"],
            client_ip=None,
            customer_id=int(customer_id) if customer_id is not None else None,
            assigned_user_id=actor_user_id,
            linked_from_request_id=int(linked_from_id) if linked_from_id is not None else None,
            version=1,
            service_details_json=json.dumps(service_details, ensure_ascii=False),
            created_at=now_utc,
            updated_at=now_utc,
        )

        persisted, created_new = self.repo.create_with_lot_lines(entity, lot_lines)
        raw_token: Optional[str] = None
        if created_new:
            self.audit_repo.add_audit_log(
                service_request_id=persisted.id,
                action=ServiceRequestAuditAction.CREATED_INTERNAL.value,
                previous_status=None,
                new_status=persisted.status,
                actor_user_id=actor_user_id,
                actor_username=actor_username,
                change_summary=f"Tiếp nhận yêu cầu nội bộ {persisted.request_code} ({persisted.service_type})",
            )
            self.db.commit()
            if raw_data.get("issue_lookup_token", True):
                raw_token = self.token_service.issue_initial_token(
                    persisted.id,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    reason="Cấp ban đầu khi SAL tạo yêu cầu nội bộ",
                )

        self.db.expire_all()
        logger.info("SAL '%s' created INTERNAL ServiceRequest %s", actor_username, persisted.request_code)
        return self.get_request_detail(persisted.request_code, issued_lookup_token=raw_token)

    def attach_customer(
        self,
        request_code: str,
        *,
        customer_id: int,
        version: int,
        actor_user_id: int,
        actor_username: str,
    ) -> SalesRequestDetail:
        """SAL-02 US2: Link an ACTIVE Customer (SAL-01) without altering original WEBSITE fields."""
        req = self._get_or_404(request_code)
        if req.status in {ServiceRequestStatus.CONFIRMED.value, ServiceRequestStatus.CLOSED_LOST.value}:
            raise BusinessRuleViolationError("Không thể đổi khách hàng cho yêu cầu đã CONFIRMED hoặc CLOSED_LOST.")

        if req.version != version:
            raise ConcurrencyConflictError("Yêu cầu dịch vụ vừa bị thay đổi bởi phiên làm việc khác. Vui lòng tải lại.")

        customer = self.customer_service.assert_customer_active_for_order(customer_id)
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        ok = self.repo.update_with_version_lock(
            req.id,
            version,
            {
                "customer_id": customer.id,
                "assigned_user_id": actor_user_id,
                "updated_at": now_utc,
            },
        )
        if not ok:
            self.db.rollback()
            raise ConcurrencyConflictError("Xung đột phiên bản khi gắn khách hàng. Vui lòng tải lại yêu cầu.")

        self.audit_repo.add_audit_log(
            service_request_id=req.id,
            action=ServiceRequestAuditAction.CUSTOMER_ATTACHED.value,
            previous_status=req.status,
            new_status=req.status,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            change_summary=f"Đối chiếu gắn khách hàng {customer.customer_code} - {customer.name}",
        )
        self.db.commit()
        self.db.expire_all()
        return self.get_request_detail(req.request_code)

    def add_clarification(
        self,
        request_code: str,
        *,
        contact_channel: str,
        summary: str,
        supplemental_details: Optional[Dict[str, Any]],
        version: int,
        actor_user_id: int,
        actor_username: str,
    ) -> SalesRequestDetail:
        """
        SAL-02 US2: Append TPL-SAL-002 clarification without modifying original WEBSITE submission data.
        """
        req = self._get_or_404(request_code)
        if req.status in {ServiceRequestStatus.CONFIRMED.value, ServiceRequestStatus.CLOSED_LOST.value}:
            raise BusinessRuleViolationError("Không thể ghi thêm bản làm rõ cho yêu cầu đã CONFIRMED hoặc CLOSED_LOST.")

        if req.version != version:
            raise ConcurrencyConflictError("Yêu cầu vừa được cập nhật ở phiên khác. Vui lòng tải lại trước khi lưu làm rõ.")

        clean_summary = ServiceRequestService.sanitize_plain_text(summary)
        if len(clean_summary) < 3 or len(clean_summary) > 1000:
            raise BusinessRuleViolationError("Nội dung làm rõ phải dài từ 3 đến 1000 ký tự.")

        clean_supp = self._sanitize_dict(supplemental_details)
        if "estimated_weight_kg" in clean_supp:
            try:
                if float(clean_supp["estimated_weight_kg"]) <= 0:
                    raise BusinessRuleViolationError("Khối lượng bổ sung phải lớn hơn 0.")
            except (TypeError, ValueError) as exc:
                raise BusinessRuleViolationError("Khối lượng bổ sung phải là số dương hợp lệ.") from exc

        supp_json = json.dumps(clean_supp, ensure_ascii=False) if clean_supp else None
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)

        ok = self.repo.update_with_version_lock(
            req.id,
            version,
            {
                "assigned_user_id": actor_user_id,
                "updated_at": now_utc,
            },
        )
        if not ok:
            self.db.rollback()
            raise ConcurrencyConflictError("Xung đột phiên bản khi thêm bản làm rõ.")

        self.audit_repo.add_clarification(
            service_request_id=req.id,
            contact_channel=contact_channel,
            summary=clean_summary,
            supplemental_details_json=supp_json,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
        )
        self.audit_repo.add_audit_log(
            service_request_id=req.id,
            action=ServiceRequestAuditAction.CLARIFICATION_ADDED.value,
            previous_status=req.status,
            new_status=req.status,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            change_summary=f"Bổ sung làm rõ ({contact_channel}): {clean_summary[:200]}",
        )
        self.db.commit()
        self.db.expire_all()
        return self.get_request_detail(req.request_code)

    def transition_status(
        self,
        request_code: str,
        *,
        target_status: str,
        reason: Optional[str],
        version: int,
        actor_user_id: int,
        actor_username: str,
    ) -> SalesRequestDetail:
        """
        SAL-02 US3: Strictly enforce SRS Section 4.1 state machine:
        NEW -> CLARIFYING | CLOSED_LOST
        CLARIFYING -> QUOTING | CLOSED_LOST
        QUOTING -> CLARIFYING | CLOSED_LOST (CONFIRMED handled only upon ServiceOrder creation)
        CONFIRMED / CLOSED_LOST cannot downgrade or reopen.
        """
        req = self._get_or_404(request_code)
        if req.version != version:
            raise ConcurrencyConflictError("Trạng thái yêu cầu vừa thay đổi bởi người khác. Vui lòng tải lại.")

        allowed_targets = ALLOWED_STATUS_TRANSITIONS.get(req.status, set())
        if target_status not in allowed_targets:
            raise BusinessRuleViolationError(
                f"Không thể chuyển trạng thái từ '{req.status}' sang '{target_status}' theo quy trình Mục 4.1 SRS."
            )

        clean_reason = ServiceRequestService.sanitize_plain_text(reason)

        if target_status == ServiceRequestStatus.CLOSED_LOST.value:
            if len(clean_reason) < 3 or len(clean_reason) > 500:
                raise BusinessRuleViolationError("Đóng yêu cầu (CLOSED_LOST) bắt buộc nhập lý do rõ ràng (3–500 ký tự).")

        if target_status == ServiceRequestStatus.QUOTING.value:
            if req.customer_id is None or req.customer is None:
                raise BusinessRuleViolationError("Phải đối chiếu và gắn một hồ sơ khách hàng ACTIVE trước khi chuyển sang QUOTING.")
            if req.customer.status != CustomerStatus.ACTIVE.value:
                raise BusinessRuleViolationError(
                    f"Khách hàng '{req.customer.customer_code}' đang ở trạng thái INACTIVE, không thể chuyển yêu cầu sang QUOTING."
                )
            effective_details = self._compute_effective_details(req)
            self._validate_effective_completeness(req.service_type, effective_details, req.lot_lines or [])

        previous_status = req.status
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        update_vals: Dict[str, Any] = {
            "status": target_status,
            "assigned_user_id": actor_user_id,
            "updated_at": now_utc,
        }
        if target_status == ServiceRequestStatus.CLOSED_LOST.value:
            update_vals["closed_reason"] = clean_reason

        ok = self.repo.update_with_version_lock(req.id, version, update_vals)
        if not ok:
            self.db.rollback()
            raise ConcurrencyConflictError("Xung đột phiên bản khi chuyển trạng thái yêu cầu.")

        action = (
            ServiceRequestAuditAction.CLOSED_LOST.value
            if target_status == ServiceRequestStatus.CLOSED_LOST.value
            else ServiceRequestAuditAction.STATUS_CHANGED.value
        )
        self.audit_repo.add_audit_log(
            service_request_id=req.id,
            action=action,
            previous_status=previous_status,
            new_status=target_status,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            reason=clean_reason or None,
            change_summary=f"Chuyển trạng thái yêu cầu: {previous_status} → {target_status}",
        )
        self.db.commit()
        self.db.expire_all()
        logger.info("SAL '%s' transitioned %s %s -> %s", actor_username, req.request_code, previous_status, target_status)
        return self.get_request_detail(req.request_code)

    def reissue_token_with_verification(
        self,
        request_code: str,
        *,
        verification_method: str,
        reason: str,
        actor_user_id: int,
        actor_username: str,
    ) -> SalesRequestDetail:
        """
        SAL-02 US4 / NFR-03: Require manual verification_method + reason, revoke old token immediately,
        mint 192-bit token displayed once, and audit without logging plaintext token (NFR-08).
        """
        clean_method = ServiceRequestService.sanitize_plain_text(verification_method)
        clean_reason = ServiceRequestService.sanitize_plain_text(reason)
        if len(clean_method) < 3 or len(clean_method) > 200:
            raise BusinessRuleViolationError("Vui lòng nhập phương thức xác minh thủ công người liên hệ (3–200 ký tự).")
        if len(clean_reason) < 3 or len(clean_reason) > 500:
            raise BusinessRuleViolationError("Vui lòng nhập lý do thu hồi/cấp lại token (3–500 ký tự).")

        req = self._get_or_404(request_code)
        reissued = self.token_service.reissue_token_by_sal(
            request_code=req.request_code,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            reason=clean_reason,
            verification_method=clean_method,
        )
        self.audit_repo.add_audit_log(
            service_request_id=req.id,
            action=ServiceRequestAuditAction.TOKEN_REISSUED.value,
            previous_status=req.status,
            new_status=req.status,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            reason=clean_reason,
            change_summary=f"Thu hồi token cũ & cấp token mới sau xác minh thủ công ({clean_method})",
        )
        self.db.commit()
        self.db.expire_all()
        return self.get_request_detail(req.request_code, issued_lookup_token=reissued.lookup_token)
