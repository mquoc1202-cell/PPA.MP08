import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core.exceptions import BusinessRuleViolationError, EntityNotFoundError
from src.core.logging import get_logger
from src.models.public_content import PublicContent, PublicPageType, PublishStatus
from src.models.public_content_audit import ContentAuditAction, PublicContentAuditLog
from src.repositories.public_content_audit_repo import PublicContentAuditRepository
from src.repositories.public_content_repo import PublicContentRepository
from src.schemas.cms_content import (
    CmsContentAuditItem,
    CmsContentCreateRequest,
    CmsContentDetail,
    CmsContentPreview,
    CmsContentSummary,
    CmsContentUpdateRequest,
)
from src.services.public_content_service import PublicContentService

logger = get_logger("cms_content_service")
HCM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class CmsContentValidationError(Exception):
    """Form validation error carrying per-field messages for SSR re-rendering."""

    def __init__(self, field_errors: Dict[str, str], message: str):
        self.field_errors = field_errors
        self.message = message
        super().__init__(message)


class CmsContentService:
    """
    Business logic for PUB-05 Public Website Content Management (ADM only).
    Enforces BR-16 (preserve ServiceRequest, no hard delete), BR-17 (immutable audit),
    FR-006 (protect last PUBLISHED service), FR-007 (protect last active contact channel),
    and NFR-12 (allowlist HTML XSS sanitization).
    """

    def __init__(self, db: Session):
        self.db = db
        self.repo = PublicContentRepository(db)
        self.audit_repo = PublicContentAuditRepository(db)
        self.public_service = PublicContentService(db)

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
    def _parse_metadata_dict(metadata_json: Optional[str]) -> Dict[str, Any]:
        if not metadata_json:
            return {}
        try:
            parsed = json.loads(metadata_json)
            return parsed if isinstance(parsed, dict) else {}
        except (ValueError, TypeError):
            return {}

    @staticmethod
    def _sanitize_metadata_value(value: Any) -> Any:
        if isinstance(value, str):
            return re.sub(r"<[^>]+>", "", value).strip()
        if isinstance(value, list):
            return [CmsContentService._sanitize_metadata_value(v) for v in value]
        if isinstance(value, dict):
            return {
                str(k): CmsContentService._sanitize_metadata_value(v)
                for k, v in value.items()
            }
        return value

    def _merge_metadata(
        self,
        *,
        page_type: str,
        raw_metadata_json: Optional[str],
        contact_hotline: Optional[str],
        contact_email: Optional[str],
        contact_address: Optional[str],
        contact_working_hours: Optional[str],
    ) -> Optional[str]:
        meta = self._parse_metadata_dict(raw_metadata_json)
        if meta:
            meta = self._sanitize_metadata_value(meta)

        if page_type == PublicPageType.CONTACT.value:
            # Structured contact fields override metadata keys if provided (or allow clearing)
            if contact_hotline is not None:
                digits = re.sub(r"[^0-9+]", "", contact_hotline.strip())
                meta["hotline_display"] = contact_hotline.strip()
                meta["hotline"] = digits if digits else ""
            if contact_email is not None:
                meta["email"] = contact_email.strip()
            if contact_address is not None:
                meta["address"] = contact_address.strip()
            if contact_working_hours is not None:
                meta["working_hours"] = contact_working_hours.strip()

        if not meta:
            return None
        return json.dumps(meta, ensure_ascii=False)

    def _validate_contact_channels(self, metadata_json: Optional[str]) -> None:
        """FR-007: Validate at least one valid contact channel (hotline or email) remains."""
        meta = self._parse_metadata_dict(metadata_json)
        hotline = str(meta.get("hotline") or meta.get("hotline_display") or "").strip()
        email = str(meta.get("email") or "").strip()

        has_hotline = len(re.sub(r"\D", "", hotline)) >= 6
        if hotline and not has_hotline:
            raise BusinessRuleViolationError("Số hotline liên hệ phải chứa ít nhất 6 chữ số hợp lệ.")

        if email and not _EMAIL_RE.match(email):
            raise BusinessRuleViolationError("Email liên hệ không đúng định dạng hợp lệ.")

        has_email = bool(email and _EMAIL_RE.match(email))
        if not has_hotline and not has_email:
            raise BusinessRuleViolationError(
                "Không thể xóa phương thức liên hệ cuối cùng: phải duy trì ít nhất một hotline hoặc email hợp lệ."
            )

    def _ensure_service_and_contact_availability(
        self,
        *,
        existing: Optional[PublicContent],
        new_page_type: str,
        new_status: str,
        new_metadata_json: Optional[str],
    ) -> None:
        """FR-006 & FR-007: Never hide all services or disable/empty the last contact method."""
        if existing is not None and existing.status == PublishStatus.PUBLISHED.value:
            if existing.page_type == PublicPageType.SERVICE.value and (
                new_page_type != PublicPageType.SERVICE.value or new_status != PublishStatus.PUBLISHED.value
            ):
                remaining_services = self.repo.count_published_by_type_excluding(
                    PublicPageType.SERVICE.value, exclude_id=existing.id
                )
                if remaining_services == 0:
                    raise BusinessRuleViolationError(
                        "Không thể ẩn hoặc gỡ bỏ trang dịch vụ công khai cuối cùng khi website đang phục vụ khách hàng."
                    )

            if existing.page_type == PublicPageType.CONTACT.value and (
                new_page_type != PublicPageType.CONTACT.value or new_status != PublishStatus.PUBLISHED.value
            ):
                remaining_contacts = self.repo.count_published_by_type_excluding(
                    PublicPageType.CONTACT.value, exclude_id=existing.id
                )
                if remaining_contacts == 0:
                    raise BusinessRuleViolationError(
                        "Không thể ẩn trang thông tin liên hệ cuối cùng khi website đang phục vụ khách hàng."
                    )

        if new_page_type == PublicPageType.CONTACT.value and new_status == PublishStatus.PUBLISHED.value:
            self._validate_contact_channels(new_metadata_json)

    def _sanitize_and_check_body(self, raw_html: str) -> str:
        sanitized = self.public_service.sanitize_html(raw_html).strip()
        if not sanitized:
            raise BusinessRuleViolationError(
                "Nội dung không hợp lệ hoặc chỉ chứa mã kịch bản bị chặn (NFR-12)."
            )
        return sanitized

    @staticmethod
    def _status_to_action(new_status: str) -> str:
        if new_status == PublishStatus.PUBLISHED.value:
            return ContentAuditAction.PUBLISHED.value
        if new_status == PublishStatus.HIDDEN.value:
            return ContentAuditAction.HIDDEN.value
        return ContentAuditAction.SET_DRAFT.value

    def _to_summary(self, item: PublicContent) -> CmsContentSummary:
        return CmsContentSummary(
            id=item.id,
            slug=item.slug,
            page_type=item.page_type,
            service_code=item.service_code,
            title=item.title,
            status=item.status,
            sort_order=item.sort_order,
            updated_by=item.updated_by,
            updated_at_display=self._format_hcm(item.updated_at),
        )

    def _to_detail(self, item: PublicContent) -> CmsContentDetail:
        logs = self.audit_repo.list_by_content_id(item.id)
        audit_items = [
            CmsContentAuditItem(
                id=row.id,
                action=row.action,
                previous_status=row.previous_status,
                new_status=row.new_status,
                actor_username=row.actor_username,
                change_summary=row.change_summary,
                created_at_display=self._format_hcm(row.created_at),
            )
            for row in logs
        ]
        return CmsContentDetail(
            id=item.id,
            slug=item.slug,
            page_type=item.page_type,
            service_code=item.service_code,
            title=item.title,
            summary=item.summary,
            body_html=item.body_html,
            reference_price_note=item.reference_price_note,
            metadata_json=item.metadata_json,
            metadata=self._parse_metadata_dict(item.metadata_json),
            status=item.status,
            sort_order=item.sort_order,
            updated_by=item.updated_by,
            created_at_display=self._format_hcm(item.created_at),
            updated_at_display=self._format_hcm(item.updated_at),
            audit_logs=audit_items,
        )

    def list_contents(
        self,
        *,
        page_type: Optional[str] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[CmsContentSummary], int]:
        items, total = self.repo.list_for_cms(
            page_type=page_type or None,
            status=status or None,
            search=search or None,
            page=page,
            page_size=page_size,
        )
        return [self._to_summary(row) for row in items], total

    def get_content_detail(self, content_id: int) -> CmsContentDetail:
        item = self.repo.get_by_id(content_id)
        if item is None:
            raise EntityNotFoundError("Không tìm thấy nội dung website tương ứng.")
        return self._to_detail(item)

    def create_content(
        self,
        payload: CmsContentCreateRequest,
        *,
        actor_user_id: int,
        actor_username: str,
    ) -> CmsContentDetail:
        if self.repo.get_by_slug_any_status(payload.slug) is not None:
            raise BusinessRuleViolationError(f"Đường dẫn (slug) '{payload.slug}' đã tồn tại trong hệ thống.")

        if payload.page_type == PublicPageType.SERVICE.value and not payload.service_code:
            raise BusinessRuleViolationError("Trang loại SERVICE phải chọn mã nhóm dịch vụ (FREIGHT / RENTAL / WAREHOUSE).")

        sanitized_html = self._sanitize_and_check_body(payload.body_html)
        merged_metadata = self._merge_metadata(
            page_type=payload.page_type,
            raw_metadata_json=payload.metadata_json,
            contact_hotline=payload.contact_hotline,
            contact_email=payload.contact_email,
            contact_address=payload.contact_address,
            contact_working_hours=payload.contact_working_hours,
        )
        self._ensure_service_and_contact_availability(
            existing=None,
            new_page_type=payload.page_type,
            new_status=payload.status,
            new_metadata_json=merged_metadata,
        )

        entity = PublicContent(
            slug=payload.slug,
            page_type=payload.page_type,
            service_code=payload.service_code if payload.page_type == PublicPageType.SERVICE.value else payload.service_code,
            title=payload.title,
            summary=payload.summary,
            body_html=sanitized_html,
            reference_price_note=payload.reference_price_note,
            metadata_json=merged_metadata,
            status=payload.status,
            sort_order=payload.sort_order,
            updated_by=actor_username,
        )
        try:
            self.db.add(entity)
            self.db.flush()
            self.audit_repo.create_entry(
                public_content_id=entity.id,
                action=ContentAuditAction.CREATED.value,
                previous_status=None,
                new_status=entity.status,
                actor_user_id=actor_user_id,
                actor_username=actor_username,
                change_summary=f"Tạo mới nội dung '{entity.title}' ({entity.status})",
            )
            self.db.commit()
            self.db.refresh(entity)
        except IntegrityError as exc:
            self.db.rollback()
            raise BusinessRuleViolationError("Dữ liệu nội dung trùng khóa hoặc vi phạm ràng buộc hệ thống.") from exc

        logger.info("ADM '%s' created PublicContent id=%s slug=%s status=%s", actor_username, entity.id, entity.slug, entity.status)
        return self._to_detail(entity)

    def update_content(
        self,
        content_id: int,
        payload: CmsContentUpdateRequest,
        *,
        actor_user_id: int,
        actor_username: str,
    ) -> CmsContentDetail:
        entity = self.repo.get_by_id(content_id)
        if entity is None:
            raise EntityNotFoundError("Không tìm thấy nội dung website tương ứng.")

        slug_owner = self.repo.get_by_slug_any_status(payload.slug)
        if slug_owner is not None and slug_owner.id != entity.id:
            raise BusinessRuleViolationError(f"Đường dẫn (slug) '{payload.slug}' đã được trang khác sử dụng.")

        if payload.page_type == PublicPageType.SERVICE.value and not payload.service_code:
            raise BusinessRuleViolationError("Trang loại SERVICE phải chọn mã nhóm dịch vụ (FREIGHT / RENTAL / WAREHOUSE).")

        sanitized_html = self._sanitize_and_check_body(payload.body_html)

        # Preserve existing metadata if caller did not pass raw metadata_json and is only patching contact fields
        effective_raw_meta = payload.metadata_json if payload.metadata_json is not None else entity.metadata_json
        merged_metadata = self._merge_metadata(
            page_type=payload.page_type,
            raw_metadata_json=effective_raw_meta,
            contact_hotline=payload.contact_hotline,
            contact_email=payload.contact_email,
            contact_address=payload.contact_address,
            contact_working_hours=payload.contact_working_hours,
        )

        self._ensure_service_and_contact_availability(
            existing=entity,
            new_page_type=payload.page_type,
            new_status=payload.status,
            new_metadata_json=merged_metadata,
        )

        prev_status = entity.status
        entity.slug = payload.slug
        entity.page_type = payload.page_type
        entity.service_code = payload.service_code
        entity.title = payload.title
        entity.summary = payload.summary
        entity.body_html = sanitized_html
        entity.reference_price_note = payload.reference_price_note
        entity.metadata_json = merged_metadata
        entity.status = payload.status
        entity.sort_order = payload.sort_order
        entity.updated_by = actor_username
        entity.updated_at = datetime.now(timezone.utc)

        action = (
            self._status_to_action(payload.status)
            if payload.status != prev_status
            else ContentAuditAction.UPDATED.value
        )
        summary_text = (
            payload.change_summary.strip()
            if payload.change_summary and payload.change_summary.strip()
            else f"Cập nhật nội dung '{entity.title}' ({prev_status} → {entity.status})"
        )
        self.audit_repo.create_entry(
            public_content_id=entity.id,
            action=action,
            previous_status=prev_status,
            new_status=entity.status,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            change_summary=summary_text[:500],
        )
        self.db.commit()
        self.db.refresh(entity)

        logger.info("ADM '%s' updated PublicContent id=%s (%s -> %s)", actor_username, entity.id, prev_status, entity.status)
        return self._to_detail(entity)

    def change_status(
        self,
        content_id: int,
        new_status: str,
        *,
        actor_user_id: int,
        actor_username: str,
        reason: Optional[str] = None,
    ) -> CmsContentDetail:
        entity = self.repo.get_by_id(content_id)
        if entity is None:
            raise EntityNotFoundError("Không tìm thấy nội dung website tương ứng.")

        if new_status not in {s.value for s in PublishStatus}:
            raise BusinessRuleViolationError("Trạng thái xuất bản không hợp lệ (DRAFT / PUBLISHED / HIDDEN).")

        if entity.status == new_status:
            return self._to_detail(entity)

        self._ensure_service_and_contact_availability(
            existing=entity,
            new_page_type=entity.page_type,
            new_status=new_status,
            new_metadata_json=entity.metadata_json,
        )

        prev_status = entity.status
        entity.status = new_status
        entity.updated_by = actor_username
        entity.updated_at = datetime.now(timezone.utc)

        summary_text = (
            reason.strip()
            if reason and reason.strip()
            else f"Chuyển trạng thái '{entity.title}': {prev_status} → {new_status}"
        )
        self.audit_repo.create_entry(
            public_content_id=entity.id,
            action=self._status_to_action(new_status),
            previous_status=prev_status,
            new_status=new_status,
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            change_summary=summary_text[:500],
        )
        self.db.commit()
        self.db.refresh(entity)

        logger.info("ADM '%s' changed PublicContent id=%s status %s -> %s", actor_username, entity.id, prev_status, new_status)
        return self._to_detail(entity)

    def get_preview(self, content_id: int) -> CmsContentPreview:
        entity = self.repo.get_by_id(content_id)
        if entity is None:
            raise EntityNotFoundError("Không tìm thấy nội dung website tương ứng.")
        public_view = self.public_service._to_view(entity)
        is_pub = entity.status == PublishStatus.PUBLISHED.value
        notice = (
            "Nội dung này đang ở trạng thái PUBLISHED trên website công khai."
            if is_pub
            else f"CHẾ ĐỘ XEM TRƯỚC NỘI BỘ (ADM) — Trạng thái hiện tại: {entity.status}. Khách truy cập công khai chưa thể xem trang này."
        )
        return CmsContentPreview(
            id=entity.id,
            status=entity.status,
            is_published=is_pub,
            public_view=public_view,
            preview_notice=notice,
        )
