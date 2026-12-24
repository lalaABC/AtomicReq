from typing import Literal

from pydantic import BaseModel, Field

UserRole = Literal["bd", "pm", "qa", "reviewer", "admin"]


class LoginRequest(BaseModel):
    tenant_code: str = Field(default="default", min_length=1)
    email: str = Field(min_length=3)
    password: str = Field(min_length=1)


class UserCreateRequest(BaseModel):
    email: str = Field(min_length=3)
    display_name: str = Field(default="", max_length=80)
    password: str = Field(min_length=8, max_length=128)
    role: str = Field(default="bd", min_length=1, max_length=64)
    role_ids: list[str] | None = None
    department: str | None = Field(default=None, max_length=128)


class UserUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, max_length=80)
    role: str | None = Field(default=None, min_length=1, max_length=64)
    department: str | None = Field(default=None, max_length=128)
    is_active: bool | None = None


class ResetPasswordRequest(BaseModel):
    # 与前端文案「至少 8 位」一致；过短由 FastAPI 校验直接返回 422。
    new_password: str = Field(min_length=8, max_length=128)


class PasswordResetResult(BaseModel):
    id: str
    email: str
    password_reset: bool = True


class UserInfo(BaseModel):
    id: str
    tenant_id: str
    tenant_code: str
    email: str
    display_name: str
    role: str
    department: str | None = None
    is_superuser: bool
    is_active: bool = True
    # 多角色与权限并集：前端据此决定菜单可见性、审阅只读态与工时编辑权。
    data_scope: str = "own"
    roles: list[str] = Field(default_factory=list)
    role_ids: list[str] = Field(default_factory=list)
    role_names: list[str] = Field(default_factory=list)
    permissions: list[str] = Field(default_factory=list)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserInfo
