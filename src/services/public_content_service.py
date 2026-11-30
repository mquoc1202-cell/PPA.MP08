import html
import json
import re
from html.parser import HTMLParser
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from src.core.exceptions import EntityNotFoundError
from src.core.logging import get_logger
from src.models.public_content import PublicContent, PublicPageType, PublicServiceCode
from src.repositories.public_content_repo import PublicContentRepository
from src.schemas.public_content import (
    PublicContentView,
    PublicHomeContext,
    ServiceRequestEntryView,
)

logger = get_logger("public_content_service")

PRICE_DISCLAIMER_TEXT = (
    "Giá tham khảo — không phải báo giá cam kết. "
    "Đơn giá chính thức được xác nhận qua quy trình báo giá theo yêu cầu cụ thể."
)

SERVICE_LABELS = {
    PublicServiceCode.FREIGHT.value: "Vận tải hàng hóa nội địa",
    PublicServiceCode.RENTAL.value: "Thuê xe tải không kèm tài xế",
    PublicServiceCode.WAREHOUSE.value: "Kho lưu ngắn hạn & trung chuyển",
}

_ALLOWED_TAGS = {
    "p", "br", "strong", "b", "em", "i", "u",
    "ul", "ol", "li", "h2", "h3", "h4", "h5",
    "blockquote", "table", "thead", "tbody", "tr", "th", "td",
    "a", "span", "div", "hr",
}
_VOID_TAGS = {"br", "hr"}
_DROP_CONTENT_TAGS = {"script", "style", "iframe", "object", "embed", "svg", "math", "form"}
_SAFE_CLASS_RE = re.compile(r"^[a-zA-Z0-9 _-]+$")


def _is_safe_url(url: str) -> bool:
    cleaned = url.strip()
    if not cleaned:
        return False
    lower = cleaned.lower()
    if lower.startswith(("http://", "https://", "mailto:", "tel:", "/")):
        return True
    return False


class _AllowlistHTMLSanitizer(HTMLParser):
    """Strict allowlist HTML sanitizer mitigating XSS payloads (NFR-12)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self._chunks: List[str] = []
        self._drop_depth: int = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        tag_l = tag.lower()
        if tag_l in _DROP_CONTENT_TAGS:
            self._drop_depth += 1
            return
        if self._drop_depth > 0 or tag_l not in _ALLOWED_TAGS:
            return

        safe_attrs: List[str] = []
        has_blank_target = False
        for attr_name, attr_val in attrs:
            name_l = attr_name.lower()
            if name_l.startswith("on") or name_l == "style":
                continue
            val = attr_val or ""
            if tag_l == "a" and name_l == "href":
                if _is_safe_url(val):
                    safe_attrs.append(f'href="{html.escape(val.strip(), quote=True)}"')
            elif tag_l == "a" and name_l == "target" and val == "_blank":
                has_blank_target = True
                safe_attrs.append('target="_blank"')
            elif tag_l == "a" and name_l == "title":
                safe_attrs.append(f'title="{html.escape(val, quote=True)}"')
            elif tag_l in {"th", "td"} and name_l in {"colspan", "rowspan"} and val.isdigit():
                safe_attrs.append(f'{name_l}="{val}"')
            elif name_l == "class" and _SAFE_CLASS_RE.match(val):
                safe_attrs.append(f'class="{html.escape(val, quote=True)}"')

        if has_blank_target:
            safe_attrs.append('rel="noopener noreferrer"')

        attr_str = (" " + " ".join(safe_attrs)) if safe_attrs else ""
        self._chunks.append(f"<{tag_l}{attr_str}>")

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l in _DROP_CONTENT_TAGS:
            if self._drop_depth > 0:
                self._drop_depth -= 1
            return
        if self._drop_depth > 0 or tag_l not in _ALLOWED_TAGS or tag_l in _VOID_TAGS:
            return
        self._chunks.append(f"</{tag_l}>")

    def handle_data(self, data: str) -> None:
        if self._drop_depth == 0:
            self._chunks.append(html.escape(data, quote=False))

    def handle_entityref(self, name: str) -> None:
        if self._drop_depth == 0:
            self._chunks.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if self._drop_depth == 0:
            self._chunks.append(f"&#{name};")

    def get_sanitized(self) -> str:
        return "".join(self._chunks)


class PublicContentService:
    """Business logic for reading and sanitizing published public website content (PUB-01)."""

    def __init__(self, db: Session):
        self.repo = PublicContentRepository(db)

    @staticmethod
    def sanitize_html(raw_html: Optional[str]) -> str:
        """Sanitize CMS HTML content to prevent script/dangerous markup execution (NFR-12)."""
        if not raw_html:
            return ""
        parser = _AllowlistHTMLSanitizer()
        parser.feed(raw_html)
        parser.close()
        return parser.get_sanitized()

    @staticmethod
    def _parse_metadata(metadata_json: Optional[str]) -> Dict[str, Any]:
        if not metadata_json:
            return {}
        try:
            parsed = json.loads(metadata_json)
            return parsed if isinstance(parsed, dict) else {}
        except (ValueError, TypeError) as exc:
            logger.warning("Invalid metadata_json in PublicContent: %s", exc)
            return {}

    def _to_view(self, item: PublicContent) -> PublicContentView:
        price_note = item.reference_price_note.strip() if item.reference_price_note else None
        return PublicContentView(
            slug=item.slug,
            page_type=item.page_type,
            service_code=item.service_code,
            title=item.title,
            summary=item.summary,
            body_html=self.sanitize_html(item.body_html),
            reference_price_note=price_note,
            price_disclaimer=PRICE_DISCLAIMER_TEXT if price_note else None,
            metadata=self._parse_metadata(item.metadata_json),
        )

    def get_home_context(self) -> PublicHomeContext:
        """Load public homepage sections using only PUBLISHED records."""
        hero = self.repo.get_published_first_by_type(PublicPageType.HOME)
        about = self.repo.get_published_first_by_type(PublicPageType.ABOUT)
        services = self.repo.list_published_by_type(PublicPageType.SERVICE)
        process = self.repo.get_published_first_by_type(PublicPageType.PROCESS)
        contact = self.repo.get_published_first_by_type(PublicPageType.CONTACT)

        return PublicHomeContext(
            hero=self._to_view(hero) if hero else None,
            about_summary=self._to_view(about) if about else None,
            services=[self._to_view(s) for s in services],
            process_preview=self._to_view(process) if process else None,
            contact=self._to_view(contact) if contact else None,
        )

    def get_contact_info(self) -> Optional[PublicContentView]:
        """Return PUBLISHED company contact info for footer and header links."""
        contact = self.repo.get_published_first_by_type(PublicPageType.CONTACT)
        return self._to_view(contact) if contact else None

    def list_published_services(self) -> List[PublicContentView]:
        """Return all PUBLISHED service entries ordered by sort_order."""
        return [self._to_view(item) for item in self.repo.list_published_by_type(PublicPageType.SERVICE)]

    def get_published_service_by_slug(self, slug: str) -> PublicContentView:
        """Return a PUBLISHED service by slug; raise EntityNotFoundError (404) if draft/hidden/missing."""
        item = self.repo.get_published_by_slug(slug)
        if not item or item.page_type != PublicPageType.SERVICE.value:
            raise EntityNotFoundError("Không tìm thấy dịch vụ công khai hoặc nội dung chưa được xuất bản.")
        return self._to_view(item)

    def get_published_page_by_type(self, page_type: PublicPageType) -> PublicContentView:
        """Return primary PUBLISHED page for a given section; raise EntityNotFoundError if unavailable."""
        item = self.repo.get_published_first_by_type(page_type)
        if not item:
            raise EntityNotFoundError("Nội dung công khai hiện chưa được xuất bản.")
        return self._to_view(item)

    def get_published_page_by_slug(self, slug: str) -> PublicContentView:
        """Return any PUBLISHED page by slug; strictly reject DRAFT/HIDDEN with 404 (FR-003)."""
        item = self.repo.get_published_by_slug(slug)
        if not item:
            raise EntityNotFoundError("Trang nội dung không tồn tại hoặc chưa được công bố.")
        return self._to_view(item)

    def get_service_request_entry(self, service_code: Optional[str]) -> ServiceRequestEntryView:
        """Build pre-PUB-02 service request navigation context with optional pre-selected service."""
        normalized = service_code.strip().upper() if service_code else None
        valid_service: Optional[str] = None
        service_label: Optional[str] = None
        service_summary: Optional[str] = None

        if normalized in SERVICE_LABELS:
            valid_service = normalized
            published_service = self.repo.get_published_service_by_code(normalized)
            if published_service:
                service_label = published_service.title
                service_summary = published_service.summary
            else:
                service_label = SERVICE_LABELS[normalized]

        return ServiceRequestEntryView(
            selected_service=valid_service,
            service_label=service_label,
            service_summary=service_summary,
            contact=self.get_contact_info(),
        )
