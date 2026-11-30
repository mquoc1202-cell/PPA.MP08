from datetime import datetime, timezone
import secrets
from typing import Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core.exceptions import (
    BusinessRuleViolationError,
    ConflictError,
    EntityNotFoundError,
)
from src.core.logging import get_logger
from src.models.customer import Customer, CustomerStatus
from src.models.customer_audit import CustomerAuditAction
from src.models.order_snapshot import OrderCustomerSnapshot
from src.repositories.customer_audit_repo import CustomerAuditRepository
from src.repositories.customer_repo import CustomerRepository
from src.schemas.customer import (
    CustomerAuditItem,
    CustomerCreateRequest,
    CustomerDetail,
    CustomerRelatedOrderItem,
    CustomerRelatedRequestItem,
    CustomerSummary,
    CustomerUpdateRequest,
    DuplicateCustomerCandidate,
)
from src.services.service_request_service import ServiceRequestService

logger = get_logger("customer_service")
HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


class DuplicateCustomerDetectedError(ConflictError):
    """Raised when normalized phone or email matches existing customer(s) without override confirmation."""

    def __init__(self, message: str, duplicate_candidates: List[DuplicateCustomerCandidate]):
        super().__init__(message)
        self.duplicate_candidates = duplicate_candidates


class ConcurrencyConflictError(ConflictError):
    """Raised when optimistic version check fails during concurrent customer edits."""


class CustomerService:
    """
    Business logic for SAL-01 Customer Profile Management.
    Enforces BR-01 (immutable CUS code), BR-16 (no hard delete, block INACTIVE orders, freeze order snapshots),
    BR-17 (immutable audit log), NFR-12 (script sanitization), and anti-auto-merge duplicate warnings.
    """

    def __init__(self, db: Session):
        self.db = db
        self.repo = CustomerRepository(db)
        self.audit_repo = CustomerAuditRepository(db)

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
    def generate_customer_code() -> str:
        """Generate unique immutable Customer code (CUS-YYYYMMDD-XXXXXX) per BR-01."""
        now_hcm = datetime.now(HCM_TZ)
        suffix = secrets.token_hex(3).upper()
        return f"CUS-{now_hcm.strftime('%Y%m%d')}-{suffix}"

    @staticmethod
    def phone_match_variants(normalized_phone: str) -> List[str]:
        """
        Compute equivalent domestic/international phone forms (0xxx <-> +84xxx <-> 84xxx)
        so duplicate detection catches equivalent Vietnamese numbers without auto-merging.
        """
        variants = {normalized_phone}
        if normalized_phone.startswith("+840") and len(normalized_phone) > 5:
            tail = normalized_phone[4:]
            variants.update({f"0{tail}", f"+84{tail}", f"84{tail}"})
        elif normalized_phone.startswith("+84") and len(normalized_phone) > 4:
            tail = normalized_phone[3:]
            variants.update({f"0{tail}", f"84{tail}", f"+840{tail}"})
        elif normalized_phone.startswith("84") and len(normalized_phone) >= 10:
            tail = normalized_phone[2:]
            variants.update({f"0{tail}", f"+84{tail}", f"+840{tail}"})
        elif normalized_phone.startswith("0") and len(normalized_phone) >= 9:
            tail = normalized_phone[1:]
            variants.update({f"+84{tail}", f"84{tail}", f"+840{tail}"})
        return sorted(variants)

    def _find_duplicate_candidates(
        self,
        *,
        phone_normalized: str,
        email_lower: Optional[str],
        exclude_customer_id: Optional[int] = None,
    ) -> List[DuplicateCustomerCandidate]:
        phone_variants = self.phone_match_variants(phone_normalized) if phone_normalized else []
        rows = self.repo.find_potential_duplicates(
            phone_variants=phone_variants,
            email_lower=email_lower,
            exclude_customer_id=exclude_customer_id,
        )
        candidates: List[DuplicateCustomerCandidate] = []
        phone_set = set(phone_variants)
        for row in rows:
            reasons: List[str] = []
            if row.phone_normalized in phone_set:
                reasons.append("Trùng số điện thoại")
            if email_lower and row.email and row.email.lower() == email_lower:
                reasons.append("Trùng email")
            candidates.append(
                DuplicateCustomerCandidate(
                    id=row.id,
                    customer_code=row.customer_code,
                    customer_type=row.customer_type,
                    name=row.name,
                    contact_name=row.contact_name,
                    phone_normalized=row.phone_normalized,
                    email=row.email,
                    status=row.status,
                    match_reason=" & ".join(reasons) if reasons else "Trùng thông tin liên hệ",
                )
            )
        return candidates

    def _check_duplicates_or_override(
        self,
        *,
        phone_normalized: str,
        email_lower: Optional[str],
        confirm_separate: bool,
        separate_reason: Optional[str],
        exclude_customer_id: Optional[int] = None,
    ) -> Tuple[bool, Optional[str]]:
        """
        Returns (used_separate_override, cleaned_reason).
        Raises DuplicateCustomerDetectedError (409) when potential duplicates exist without confirmation,
        or BusinessRuleViolationError (400) if confirmed without valid reason (>=3 chars).
        """
        duplicates = self._find_duplicate_candidates(
            phone_normalized=phone_normalized,
            email_lower=email_lower,
            exclude_customer_id=exclude_customer_id,
        )
        if not duplicates:
            return False, None

        if not confirm_separate:
            raise DuplicateCustomerDetectedError(
                message=(
                    f"Phát hiện {len(duplicates)} hồ sơ khách hàng có số điện thoại hoặc email trùng khớp. "
                    "Hệ thống không tự động gộp khách hàng — vui lòng chọn hồ sơ sẵn có hoặc xác nhận tạo riêng kèm lý do."
                ),
                duplicate_candidates=duplicates,
            )

        clean_reason = (separate_reason or "").strip()
        if len(clean_reason) < 3 or len(clean_reason) > 500:
            raise BusinessRuleViolationError(
                "Khi xác nhận tạo/lưu hồ sơ riêng bất chấp trùng SĐT hoặc email, vui lòng nhập lý do rõ ràng (3–500 ký tự)."
            )
        return True, clean_reason

    def _to_summary(self, row: Customer) -> CustomerSummary:
        return CustomerSummary(
            id=row.id,
            customer_code=row.customer_code,
            customer_type=row.customer_type,
            name=row.name,
            contact_name=row.contact_name,
            phone_raw=row.phone_raw,
            phone_normalized=row.phone_normalized,
            email=row.email,
            address=row.address,
            status=row.status,
            version=row.version,
            updated_at_display=self._format_hcm(row.updated_at),
        )

    def _to_detail(self, row: Customer) -> CustomerDetail:
        related_requests = [
            CustomerRelatedRequestItem(
                request_code=sr.request_code,
                source=sr.source,
                service_type=sr.service_type,
                status=sr.status,
                order_code=sr.order_code,
                created_at_display=self._format_hcm(sr.created_at),
            )
            for sr in (row.service_requests or [])
        ]
        related_orders = [
            CustomerRelatedOrderItem(
                order_code=snap.order_code,
                service_type=snap.service_type,
                order_status=snap.order_status,
                snapshot_customer_name=snap.snapshot_customer_name,
                snapshot_contact_name=snap.snapshot_contact_name,
                snapshot_phone=snap.snapshot_phone,
                created_at_display=self._format_hcm(snap.created_at),
            )
            for snap in (row.order_snapshots or [])
        ]
        audit_logs = [
            CustomerAuditItem(
                id=a.id,
                action=a.action,
                previous_status=a.previous_status,
                new_status=a.new_status,
                actor_username=a.actor_username,
                reason=a.reason,
                change_summary=a.change_summary,
                created_at_display=self._format_hcm(a.created_at),
            )
            for a in (row.audit_logs or [])
        ]
        return CustomerDetail(
            id=row.id,
            customer_code=row.customer_code,
            customer_type=row.customer_type,
            name=row.name,
            contact_name=row.contact_name,
            phone_raw=row.phone_raw,
            phone_normalized=row.phone_normalized,
            email=row.email,
            address=row.address,
            notes=row.notes,
            status=row.status,
            version=row.version,
            updated_by_username=row.updated_by_username,
            created_at_display=self._format_hcm(row.created_at),
            updated_at_display=self._format_hcm(row.updated_at),
            related_requests=related_requests,
            related_orders=related_orders,
            audit_logs=audit_logs,
        )

    def list_customers(
        self,
        *,
        status: Optional[str] = None,
        customer_type: Optional[str] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 15,
    ) -> Tuple[List[CustomerSummary], int]:
        items, total = self.repo.filter_paginated(
            status=status or None,
            customer_type=customer_type or None,
            search=search or None,
            page=page,
            page_size=page_size,
        )
        return [self._to_summary(r) for r in items], total

    def get_customer_detail(self, customer_id: int) -> CustomerDetail:
        row = self.repo.get_detail_with_relations(customer_id)
        if row is None:
            raise EntityNotFoundError("Không tìm thấy hồ sơ khách hàng tương ứng.")
        return self._to_detail(row)

    def create_customer(
        self,
        payload: CustomerCreateRequest,
        *,
        actor_user_id: int,
        actor_username: str,
    ) -> CustomerDetail:
        phone_normalized = ServiceRequestService.normalize_phone(payload.phone)
        email_lower = payload.email.lower() if payload.email else None

        used_override, override_reason = self._check_duplicates_or_override(
            phone_normalized=phone_normalized,
            email_lower=email_lower,
            confirm_separate=payload.confirm_separate_creation,
            separate_reason=payload.separate_creation_reason,
            exclude_customer_id=None,
        )

        created_entity: Optional[Customer] = None
        for _ in range(5):
            code = self.generate_customer_code()
            entity = Customer(
                customer_code=code,
                customer_type=payload.customer_type,
                name=payload.name,
                contact_name=payload.contact_name,
                phone_raw=payload.phone.strip(),
                phone_normalized=phone_normalized,
                email=email_lower,
                address=payload.address,
                notes=payload.notes,
                status=CustomerStatus.ACTIVE.value,
                version=1,
                created_by_user_id=actor_user_id,
                updated_by_username=actor_username,
            )
            try:
                self.db.add(entity)
                self.db.flush()
                action = (
                    CustomerAuditAction.CREATED_SEPARATE_OVERRIDE.value
                    if used_override
                    else CustomerAuditAction.CREATED.value
                )
                summary_msg = f"Tạo mới hồ sơ khách hàng '{entity.name}' ({entity.customer_code})"
                self.audit_repo.create_entry(
                    customer_id=entity.id,
                    action=action,
                    previous_status=None,
                    new_status=entity.status,
                    actor_user_id=actor_user_id,
                    actor_username=actor_username,
                    reason=override_reason,
                    change_summary=summary_msg,
                )
                self.db.commit()
                created_entity = entity
                break
            except IntegrityError:
                self.db.rollback()
                continue

        if created_entity is None:
            raise BusinessRuleViolationError("Không thể cấp mã khách hàng duy nhất, vui lòng thử lại.")

        logger.info(
            "SAL '%s' created Customer %s (override=%s)",
            actor_username,
            created_entity.customer_code,
            used_override,
        )
        return self.get_customer_detail(created_entity.id)

    def update_customer(
        self,
        customer_id: int,
        payload: CustomerUpdateRequest,
        *,
        actor_user_id: int,
        actor_username: str,
    ) -> CustomerDetail:
        existing = self.repo.get_by_id(customer_id)
        if existing is None:
            raise EntityNotFoundError("Không tìm thấy hồ sơ khách hàng tương ứng.")

        if existing.version != payload.version:
            raise ConcurrencyConflictError(
                "Hồ sơ khách hàng vừa được người khác cập nhật trước đó. Vui lòng tải lại dữ liệu mới nhất trước khi lưu."
            )

        phone_normalized = ServiceRequestService.normalize_phone(payload.phone)
        email_lower = payload.email.lower() if payload.email else None

        phone_changed = phone_normalized not in set(self.phone_match_variants(existing.phone_normalized))
        email_changed = email_lower is not None and email_lower != (existing.email or "").lower()

        used_override = False
        override_reason = None
        if phone_changed or email_changed:
            used_override, override_reason = self._check_duplicates_or_override(
                phone_normalized=phone_normalized if phone_changed else "",
                email_lower=email_lower if email_changed else None,
                confirm_separate=payload.confirm_separate_creation,
                separate_reason=payload.separate_creation_reason,
                exclude_customer_id=customer_id,
            )

        # Build concise BR-17 diff summary before mutation
        changes: List[str] = []
        diff_pairs = [
            ("Loại", existing.customer_type, payload.customer_type),
            ("Tên", existing.name, payload.name),
            ("Người liên hệ", existing.contact_name, payload.contact_name),
            ("SĐT", existing.phone_normalized, phone_normalized),
            ("Email", existing.email or "—", email_lower or "—"),
            ("Địa chỉ", existing.address or "—", payload.address or "—"),
        ]
        for label, old_val, new_val in diff_pairs:
            if old_val != new_val:
                changes.append(f"{label}: {old_val} → {new_val}")
        if (existing.notes or "") != (payload.notes or ""):
            changes.append("Cập nhật ghi chú")

        now_utc = datetime.now(timezone.utc)
        update_values: Dict[str, object] = {
            "customer_type": payload.customer_type,
            "name": payload.name,
            "contact_name": payload.contact_name,
            "phone_raw": payload.phone.strip(),
            "phone_normalized": phone_normalized,
            "email": email_lower,
            "address": payload.address,
            "notes": payload.notes,
            "updated_by_username": actor_username,
            "updated_at": now_utc,
        }

        updated = self.repo.update_with_version_lock(customer_id, payload.version, update_values)
        if not updated:
            self.db.rollback()
            raise ConcurrencyConflictError(
                "Hồ sơ khách hàng vừa bị thay đổi đồng thời bởi phiên làm việc khác. Vui lòng tải lại trước khi lưu."
            )

        action = (
            CustomerAuditAction.UPDATED_SEPARATE_OVERRIDE.value
            if used_override
            else CustomerAuditAction.UPDATED.value
        )
        summary_text = "; ".join(changes) if changes else "Xác nhận lưu hồ sơ không thay đổi trường chính"
        self.audit_repo.create_entry(
            customer_id=customer_id,
            action=action,
            previous_status=existing.status,
            new_status=existing.status,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            reason=override_reason,
            change_summary=summary_text[:1000],
        )
        self.db.commit()
        # Expire cached state so subsequent detail load returns refreshed fields & version
        self.db.expire_all()

        logger.info("SAL '%s' updated Customer %s (version %d -> %d)", actor_username, existing.customer_code, payload.version, payload.version + 1)
        return self.get_customer_detail(customer_id)

    def change_status(
        self,
        customer_id: int,
        new_status: str,
        reason: str,
        *,
        actor_user_id: int,
        actor_username: str,
    ) -> CustomerDetail:
        existing = self.repo.get_by_id(customer_id)
        if existing is None:
            raise EntityNotFoundError("Không tìm thấy hồ sơ khách hàng tương ứng.")

        if new_status not in {s.value for s in CustomerStatus}:
            raise BusinessRuleViolationError("Trạng thái khách hàng không hợp lệ (ACTIVE / INACTIVE).")

        clean_reason = (reason or "").strip()
        if len(clean_reason) < 3 or len(clean_reason) > 500:
            raise BusinessRuleViolationError("Vui lòng nhập lý do chuyển trạng thái (3–500 ký tự) theo BR-17.")

        if existing.status == new_status:
            return self.get_customer_detail(customer_id)

        prev_status = existing.status
        existing.status = new_status
        existing.version = existing.version + 1
        existing.updated_by_username = actor_username
        existing.updated_at = datetime.now(timezone.utc)

        action = (
            CustomerAuditAction.DEACTIVATED.value
            if new_status == CustomerStatus.INACTIVE.value
            else CustomerAuditAction.REACTIVATED.value
        )
        self.audit_repo.create_entry(
            customer_id=existing.id,
            action=action,
            previous_status=prev_status,
            new_status=new_status,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            reason=clean_reason,
            change_summary=f"Đổi trạng thái khách hàng: {prev_status} → {new_status}",
        )
        self.db.commit()
        self.db.expire_all()

        logger.info("SAL '%s' changed Customer %s status %s -> %s", actor_username, existing.customer_code, prev_status, new_status)
        return self.get_customer_detail(customer_id)

    def assert_customer_active_for_order(self, customer_id: int) -> Customer:
        """FR-006: Block creating new orders or attaching INACTIVE customer profiles."""
        customer = self.repo.get_by_id(customer_id)
        if customer is None:
            raise EntityNotFoundError("Không tìm thấy hồ sơ khách hàng để tạo đơn.")
        if customer.status != CustomerStatus.ACTIVE.value:
            raise BusinessRuleViolationError(
                f"Khách hàng '{customer.customer_code}' đang ở trạng thái INACTIVE, không thể tạo đơn dịch vụ mới."
            )
        return customer

    def create_order_snapshot_for_active_customer(
        self,
        *,
        customer_id: int,
        order_code: str,
        service_type: str,
        service_request_id: Optional[int] = None,
        order_status: str = "CONFIRMED",
    ) -> OrderCustomerSnapshot:
        """
        SAL-01 / BR-16 guard: Verifies customer is ACTIVE and freezes customer details into OrderCustomerSnapshot.
        Later edits to Customer NEVER mutate this snapshot.
        """
        customer = self.assert_customer_active_for_order(customer_id)
        snapshot = OrderCustomerSnapshot(
            customer_id=customer.id,
            service_request_id=service_request_id,
            order_code=order_code,
            service_type=service_type,
            order_status=order_status,
            snapshot_customer_code=customer.customer_code,
            snapshot_customer_type=customer.customer_type,
            snapshot_customer_name=customer.name,
            snapshot_contact_name=customer.contact_name,
            snapshot_phone=customer.phone_normalized,
            snapshot_email=customer.email,
            snapshot_address=customer.address,
        )
        self.db.add(snapshot)
        self.db.commit()
        self.db.refresh(snapshot)
        return snapshot
