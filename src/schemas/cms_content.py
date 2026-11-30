import json
import re
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, field_validator

from src.schemas.public_content import PublicContentView

_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_DANGEROUS_PLAIN_RE = re.compile(r"<\s*/?\s*script|javascript:|onerror\s*=|onload\s*=|<[^>]+>", re.IGNORECASE)

PageTypeLiteral = Literal[
    "HOME",
    "ABOUT",
    "SERVICE",
    "FLEET_REF",
    "WAREHOUSE_REF",
    "PROCESS",
    "FAQ",
    "CONTACT",
    "CUSTOM",
]
ServiceCodeLiteral = Literal["FREIGHT", "RENTAL", "WAREHOUSE"]
StatusLiteral = Literal["DRAFT", "PUBLISHED", "HIDDEN"]


def _reject_plain_markup(value: Optional[str], field_label: str) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if _DANGEROUS_PLAIN_RE.search(cleaned):
        raise ValueError(f"{field_label} không được chứa thẻ HTML hoặc mã kịch bản.")
    return cleaned


class _CmsContentBaseRequest(BaseModel):
    """
    Base validation schema citing data-model.md PublicContent fields for PUB-05 CMS.
    """

    slug: str = Field(..., min_length=2, max_length=120)
    page_type: PageTypeLiteral
    service_code: Optional[ServiceCodeLiteral] = None
    title: str = Field(..., min_length=1, max_length=200)
    summary: Optional[str] = Field(default=None, max_length=500)
    body_html: str = Field(..., min_length=1)
    reference_price_note: Optional[str] = Field(default=None, max_length=500)
    metadata_json: Optional[str] = None
    sort_order: int = Field(default=0, ge=0, le=9999)
    # Optional structured contact helpers for CONTACT pages
    contact_hotline: Optional[str] = Field(default=None, max_length=40)
    contact_email: Optional[str] = Field(default=None, max_length=200)
    contact_address: Optional[str] = Field(default=None, max_length=300)
    contact_working_hours: Optional[str] = Field(default=None, max_length=120)

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not _SLUG_RE.match(cleaned):
            raise ValueError("Slug chỉ được gồm chữ thường không dấu, số và dấu gạch ngang (-).")
        return cleaned

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        cleaned = _reject_plain_markup(v, "Tiêu đề")
        if not cleaned or len(cleaned) > 200:
            raise ValueError("Tiêu đề phải có độ dài từ 1 đến 200 ký tự.")
        return cleaned

    @field_validator("summary")
    @classmethod
    def validate_summary(cls, v: Optional[str]) -> Optional[str]:
        return _reject_plain_markup(v, "Tóm tắt")

    @field_validator("reference_price_note")
    @classmethod
    def validate_price_note(cls, v: Optional[str]) -> Optional[str]:
        return _reject_plain_markup(v, "Ghi chú giá tham khảo")

    @field_validator("body_html")
    @classmethod
    def validate_body_html(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Nội dung chi tiết không được để trống.")
        return cleaned

    @field_validator("metadata_json")
    @classmethod
    def validate_metadata_json(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        try:
            parsed = json.loads(v)
        except (ValueError, TypeError) as exc:
            raise ValueError("Dữ liệu cấu trúc JSON không đúng định dạng.") from exc
        if not isinstance(parsed, dict):
            raise ValueError("Dữ liệu cấu trúc metadata_json phải là một JSON object.")
        return json.dumps(parsed, ensure_ascii=False)

    @field_validator("contact_hotline", "contact_email", "contact_address", "contact_working_hours")
    @classmethod
    def validate_contact_helpers(cls, v: Optional[str], info) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return ""
        if _DANGEROUS_PLAIN_RE.search(cleaned):
            raise ValueError(f"{info.field_name} không được chứa thẻ HTML hoặc mã kịch bản.")
        return cleaned


class CmsContentCreateRequest(_CmsContentBaseRequest):
    """
    Create payload citing data-model.md CmsContentCreateRequest.slug, .page_type,
    .service_code, .title, .summary, .body_html, .reference_price_note,
    .metadata_json, .status, .sort_order.
    """

    status: StatusLiteral = "DRAFT"


class CmsContentUpdateRequest(_CmsContentBaseRequest):
    """Update payload citing data-model.md CmsContentUpdateRequest."""

    status: StatusLiteral
    change_summary: Optional[str] = Field(default=None, max_length=300)


class CmsContentStatusRequest(BaseModel):
    """
    Status transition payload citing data-model.md CmsContentStatusRequest.status
    and CmsContentStatusRequest.reason.
    """

    status: StatusLiteral
    reason: Optional[str] = Field(default=None, max_length=300)


class CmsContentAuditItem(BaseModel):
    """BR-17 immutable CMS audit entry citing data-model.md CmsContentAuditItem."""

    id: int
    action: str
    previous_status: Optional[str] = None
    new_status: str
    actor_username: str
    change_summary: Optional[str] = None
    created_at_display: str


class CmsContentSummary(BaseModel):
    """Summary item for ADM CMS list citing data-model.md CmsContentSummary."""

    id: int
    slug: str
    page_type: str
    service_code: Optional[str] = None
    title: str
    status: str
    sort_order: int
    updated_by: Optional[str] = None
    updated_at_display: str


class CmsContentDetail(CmsContentSummary):
    """Full CMS detail + BR-17 audit trail citing data-model.md CmsContentDetail."""

    summary: Optional[str] = None
    body_html: str
    reference_price_note: Optional[str] = None
    metadata_json: Optional[str] = None
    metadata: dict = Field(default_factory=dict)
    created_at_display: str
    audit_logs: List[CmsContentAuditItem] = Field(default_factory=list)


class CmsContentPreview(BaseModel):
    """ADM-only preview DTO citing data-model.md CmsContentPreview."""

    id: int
    status: str
    is_published: bool
    public_view: PublicContentView
    preview_notice: str
