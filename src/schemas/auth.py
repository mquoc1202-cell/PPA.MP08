from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50, description="Tên đăng nhập")
    password: str = Field(..., min_length=1, description="Mật khẩu")


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, description="Mật khẩu hiện tại")
    new_password: str = Field(..., min_length=8, max_length=128, description="Mật khẩu mới (tối thiểu 8 ký tự)")
    confirm_password: str = Field(..., min_length=8, max_length=128, description="Xác nhận mật khẩu mới")


class UserSession(BaseModel):
    id: int
    username: str
    full_name: str
    role: str
    roles: List[str] = Field(default_factory=list)
    must_change_password: bool = False

    @property
    def effective_roles(self) -> List[str]:
        if self.roles:
            return self.roles
        return [self.role] if self.role else []

    def has_any_role(self, allowed_roles: List[str]) -> bool:
        return any(r in allowed_roles for r in self.effective_roles)


class AuthLoginResult(BaseModel):
    """Internal service result containing authenticated user profile and server session token."""
    user: UserSession
    session_token: str


class AuthResponse(BaseModel):
    success: bool = True
    data: Optional[UserSession] = None
    error: Optional[str] = None
    meta: Dict[str, Any] = Field(default_factory=dict)


class UserProfileResponse(BaseModel):
    success: bool = True
    data: Optional[UserSession] = None
    error: Optional[str] = None
    meta: Dict[str, Any] = Field(default_factory=dict)


class ActionResponse(BaseModel):
    success: bool = True
    data: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None
    meta: Dict[str, Any] = Field(default_factory=dict)
