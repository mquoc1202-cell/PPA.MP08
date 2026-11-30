import re
from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator

VALID_CATALOG_CATEGORIES = ("SERVICE_TYPE", "VEHICLE_TYPE", "CARGO_UNIT")
EDITABLE_CATALOG_CATEGORIES = ("VEHICLE_TYPE", "CARGO_UNIT")
VALID_CATALOG_STATUSES = ("ACTIVE", "INACTIVE")


class CatalogItemCreateRequest(BaseModel):
    category: str = Field(..., description="VEHICLE_TYPE hoặc CARGO_UNIT")
    code: str = Field(..., min_length=1, max_length=30, description="Mã duy nhất")
    name: str = Field(..., min_length=1, max_length=200, description="Tên hiển thị")
    description: Optional[str] = Field(None, max_length=500)

    @field_validator("category")
    @classmethod
    def validate_category(cls, v: str) -> str:
        code = (v or "").strip().upper()
        if code not in VALID_CATALOG_CATEGORIES:
            raise ValueError("Nhóm danh mục không hợp lệ.")
        return code

    @field_validator("code")
    @classmethod
    def normalize_code(cls, v: str) -> str:
        cleaned = (v or "").strip().upper()
        if not cleaned or " " in cleaned:
            raise ValueError("Mã danh mục không được rỗng hoặc chứa khoảng trắng.")
        return cleaned

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not cleaned:
            raise ValueError("Tên danh mục không được để trống.")
        return cleaned

    @field_validator("description")
    @classmethod
    def clean_description(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None


class CatalogItemUpdateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200, description="Tên hiển thị")
    description: Optional[str] = Field(None, max_length=500)
    expected_updated_at: Optional[str] = Field(None)

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not cleaned:
            raise ValueError("Tên danh mục không được để trống.")
        return cleaned

    @field_validator("description")
    @classmethod
    def clean_description(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None


class CatalogItemStatusRequest(BaseModel):
    status: str = Field(..., description="ACTIVE hoặc INACTIVE")
    reason: Optional[str] = Field(None, max_length=500)
    expected_updated_at: Optional[str] = Field(None)

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        st = (v or "").strip().upper()
        if st not in VALID_CATALOG_STATUSES:
            raise ValueError("Trạng thái phải là ACTIVE hoặc INACTIVE.")
        return st


class FacilityConfigUpdateRequest(BaseModel):
    facility_name: str = Field(..., min_length=1, max_length=200)
    address: str = Field(..., min_length=1, max_length=300)
    contact_phone: str = Field(..., min_length=8, max_length=20)
    contact_email: Optional[str] = Field(None, max_length=120)
    notes: Optional[str] = Field(None, max_length=1000)

    @field_validator("facility_name", "address")
    @classmethod
    def validate_required_text(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not cleaned:
            raise ValueError("Trường thông tin bắt buộc không được để trống.")
        return cleaned

    @field_validator("contact_phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        raw = re.sub(r"[\s\-\.]", "", (v or "").strip())
        if not re.fullmatch(r"\+?\d{8,15}", raw):
            raise ValueError("Số điện thoại liên hệ phải gồm 8–15 chữ số (có thể bắt đầu bằng +).")
        return raw

    @field_validator("contact_email")
    @classmethod
    def validate_email(cls, v: Optional[str]) -> Optional[str]:
        if not v or not v.strip():
            return None
        cleaned = v.strip()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", cleaned):
            raise ValueError("Email liên hệ không đúng định dạng.")
        return cleaned


class CatalogItemDTO(BaseModel):
    id: int
    category: str
    code: str
    name: str
    description: Optional[str] = None
    status: str
    is_system_locked: bool
    created_at: datetime
    updated_at: datetime


class FacilityConfigDTO(BaseModel):
    id: int
    facility_code: str
    facility_name: str
    address: str
    contact_phone: str
    contact_email: Optional[str] = None
    notes: Optional[str] = None
    updated_at: datetime


class CatalogAuditLogDTO(BaseModel):
    id: int
    target_type: str
    target_code: str
    actor_username: Optional[str] = None
    action: str
    before_value: Optional[str] = None
    after_value: Optional[str] = None
    reason: Optional[str] = None
    created_at: datetime


class CatalogListResponse(BaseModel):
    success: bool = True
    data: List[CatalogItemDTO] = Field(default_factory=list)
    error: Optional[str] = None
    meta: Dict[str, Any] = Field(default_factory=dict)


class CatalogItemResponse(BaseModel):
    success: bool = True
    data: Optional[CatalogItemDTO] = None
    error: Optional[str] = None
    meta: Dict[str, Any] = Field(default_factory=dict)


class FacilityConfigResponse(BaseModel):
    success: bool = True
    data: Optional[FacilityConfigDTO] = None
    error: Optional[str] = None
    meta: Dict[str, Any] = Field(default_factory=dict)
