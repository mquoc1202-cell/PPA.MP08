from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, field_validator

VALID_ROLES = ("DSP", "SAL", "MGR", "ADM", "WHS", "FIN")


class AdminUserCreateRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50, description="Tên đăng nhập duy nhất")
    full_name: str = Field(..., min_length=1, max_length=100, description="Tên hiển thị")
    roles: List[str] = Field(..., min_length=1, description="Danh sách vai trò được gán")
    status: str = Field("ACTIVE", description="Trạng thái ban đầu (ACTIVE hoặc LOCKED)")
    initial_password: str = Field(..., min_length=8, max_length=128, description="Mật khẩu khởi tạo (>= 8 ký tự)")

    @field_validator("username")
    @classmethod
    def normalize_username(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if len(cleaned) < 3:
            raise ValueError("Tên đăng nhập phải có ít nhất 3 ký tự.")
        if " " in cleaned:
            raise ValueError("Tên đăng nhập không được chứa khoảng trắng.")
        return cleaned

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not cleaned:
            raise ValueError("Tên hiển thị không được để trống.")
        return cleaned

    @field_validator("roles")
    @classmethod
    def validate_roles(cls, v: List[str]) -> List[str]:
        unique: List[str] = []
        for r in v:
            code = (r or "").strip().upper()
            if code not in VALID_ROLES:
                raise ValueError(f"Vai trò '{r}' không hợp lệ.")
            if code not in unique:
                unique.append(code)
        if not unique:
            raise ValueError("Phải chọn ít nhất một vai trò.")
        return unique

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        code = (v or "").strip().upper()
        if code not in ("ACTIVE", "LOCKED"):
            raise ValueError("Trạng thái ban đầu phải là ACTIVE hoặc LOCKED.")
        return code

    @field_validator("initial_password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        if not v or not v.strip() or len(v) < 8:
            raise ValueError("Mật khẩu khởi tạo phải có ít nhất 8 ký tự.")
        return v


class AdminUserRolesUpdateRequest(BaseModel):
    roles: List[str] = Field(..., min_length=1, description="Danh sách vai trò mới")
    reason: str = Field(..., min_length=1, max_length=500, description="Lý do thay đổi phân quyền")
    expected_updated_at: Optional[str] = Field(None, description="Mốc updated_at để chống ghi đè đồng thời")

    @field_validator("roles")
    @classmethod
    def validate_roles(cls, v: List[str]) -> List[str]:
        unique: List[str] = []
        for r in v:
            code = (r or "").strip().upper()
            if code not in VALID_ROLES:
                raise ValueError(f"Vai trò '{r}' không hợp lệ.")
            if code not in unique:
                unique.append(code)
        if not unique:
            raise ValueError("Phải chọn ít nhất một vai trò.")
        return unique

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not cleaned:
            raise ValueError("Vui lòng nhập lý do thay đổi vai trò.")
        return cleaned


class AdminUserLockRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=500, description="Lý do khóa tài khoản")
    expected_updated_at: Optional[str] = Field(None, description="Mốc updated_at để chống ghi đè đồng thời")

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not cleaned:
            raise ValueError("Vui lòng nhập lý do khóa tài khoản.")
        return cleaned


class AdminUserUnlockRequest(BaseModel):
    reason: Optional[str] = Field("Mở khóa tài khoản theo yêu cầu quản trị", max_length=500)


class AdminUserResetPasswordRequest(BaseModel):
    new_password: str = Field(..., min_length=8, max_length=128, description="Mật khẩu mới (>= 8 ký tự)")
    reason: str = Field(..., min_length=1, max_length=500, description="Lý do đặt lại mật khẩu")

    @field_validator("new_password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        if not v or not v.strip() or len(v) < 8:
            raise ValueError("Mật khẩu mới phải có ít nhất 8 ký tự.")
        return v

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not cleaned:
            raise ValueError("Vui lòng nhập lý do đặt lại mật khẩu.")
        return cleaned


class AccountAuditLogItem(BaseModel):
    id: int
    action: str
    actor_username: Optional[str] = None
    before_value: Optional[str] = None
    after_value: Optional[str] = None
    reason: Optional[str] = None
    created_at: datetime


class AdminUserItem(BaseModel):
    id: int
    username: str
    full_name: str
    primary_role: str
    roles: List[str]
    status: str
    is_active: bool
    must_change_password: bool
    created_at: datetime
    updated_at: datetime


class AdminUserListResponse(BaseModel):
    success: bool = True
    data: List[AdminUserItem] = Field(default_factory=list)
    error: Optional[str] = None
    meta: Dict[str, Any] = Field(default_factory=dict)


class AdminUserDetailPayload(AdminUserItem):
    audit_logs: List[AccountAuditLogItem] = Field(default_factory=list)


class AdminUserDetailResponse(BaseModel):
    success: bool = True
    data: Optional[AdminUserDetailPayload] = None
    error: Optional[str] = None
    meta: Dict[str, Any] = Field(default_factory=dict)
