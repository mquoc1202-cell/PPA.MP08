import re
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, field_validator

_DANGEROUS_PATTERN = re.compile(
    r"<\s*/?\s*script|javascript:|onerror\s*=|onload\s*=|<[^>]+>",
    re.IGNORECASE,
)


def _reject_unsafe_markup(value: str, field_label: str) -> str:
    if any(ord(ch) < 32 for ch in value):
        raise ValueError(f"{field_label} chứa ký tự điều khiển không hợp lệ.")
    if _DANGEROUS_PATTERN.search(value):
        raise ValueError(f"{field_label} chứa ký tự HTML hoặc mã kịch bản không được phép.")
    return value


class PublicLookupRequest(BaseModel):
    """
    Input payload for public progress lookup (PUB-04 / NFR-03 / NFR-12).
    Cites data-model.md PublicLookupRequest.lookup_code and PublicLookupRequest.lookup_token.
    """

    lookup_code: str = Field(..., min_length=3, max_length=40)
    lookup_token: str = Field(..., min_length=8, max_length=128)

    @field_validator("lookup_code")
    @classmethod
    def validate_and_normalize_code(cls, v: str) -> str:
        cleaned = v.strip().upper()
        if len(cleaned) < 3 or len(cleaned) > 40:
            raise ValueError("Mã hồ sơ phải có từ 3 đến 40 ký tự.")
        return _reject_unsafe_markup(cleaned, "Mã hồ sơ")

    @field_validator("lookup_token")
    @classmethod
    def validate_token_input(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 8 or len(cleaned) > 128:
            raise ValueError("Token tra cứu phải có từ 8 đến 128 ký tự.")
        return _reject_unsafe_markup(cleaned, "Token tra cứu")


class PublicMilestoneItem(BaseModel):
    """
    Public-safe operational milestone item (BR-18 / POL-PUB-002).
    Cites data-model.md PublicMilestoneItem.title, PublicMilestoneItem.stage_code,
    PublicMilestoneItem.occurred_at_display, PublicMilestoneItem.detail.
    """

    title: str
    stage_code: str
    occurred_at_display: str
    detail: Optional[str] = None


class PublicSupportInfo(BaseModel):
    """
    Company support details for lookup assistance (BR-18 / POL-PUB-002).
    Cites data-model.md PublicSupportInfo.
    """

    hotline: Optional[str] = None
    email: Optional[str] = None
    working_hours: Optional[str] = None
    guidance_note: str


class PublicProgressView(BaseModel):
    """
    Strict BR-18 allowlist response for public lookup.
    Excludes PII (customer/contact/phone/email), internal notes, pricing/balances,
    driver/truck details, internal evidence, client_ip, and token hashes.
    Cites data-model.md PublicProgressView.
    """

    request_code: str
    order_code: Optional[str] = None
    service_type: Literal["FREIGHT", "RENTAL", "WAREHOUSE"]
    service_type_label: str
    request_status: str
    request_status_label: str
    public_status: Literal[
        "RECEIVED",
        "IN_PROGRESS",
        "DELAYED_OR_ISSUE",
        "DELIVERED",
        "COMPLETED",
        "CANCELLED",
        "CLOSED",
    ]
    public_status_label: str
    public_status_badge: Literal["primary", "warning", "success", "secondary", "danger"]
    has_order: bool
    submitted_at_display: str
    last_updated_at_display: str
    milestones: List[PublicMilestoneItem] = Field(default_factory=list)
    support_info: PublicSupportInfo
