"""用户相关请求/响应模型。

输入模型只处理格式与空值约定；用户名/邮箱唯一性、角色是否存在、越权与
超级管理员保护等规则由 UserService 负责。
"""

from datetime import datetime

from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from app.core.security import validate_password_strength
from app.schemas.department import DepartmentBrief
from app.schemas.role import RoleBrief

# 登录名以字母开头，允许字母、数字、下划线、点和短横线，总长 3~50
USERNAME_PATTERN = r"^[A-Za-z][A-Za-z0-9_.-]{2,49}$"


def _normalize_optional_text(value: object) -> object:
    """可选文本统一去空白，空字符串按 null 处理，便于“清空字段”。"""
    if isinstance(value, str):
        return value.strip() or None
    return value


def _unique_positive_ids(values: list[int] | None) -> list[int] | None:
    """校验关联 ID 为正整数并保持首次出现顺序去重，避免重复写关联表。"""
    if values is None:
        return None
    if any(value <= 0 for value in values):
        raise ValueError("ID 必须为正整数")
    return list(dict.fromkeys(values))


class UserCreate(BaseModel):
    """创建用户；role_ids 为初始角色，is_superuser 最终由 service 按操作者复核。"""

    username: str = Field(pattern=USERNAME_PATTERN)
    password: str = Field(min_length=8, max_length=128)
    nickname: str | None = Field(default=None, max_length=50)
    email: EmailStr | None = None
    role_ids: list[int] = Field(default_factory=list)
    dept_id: int | None = Field(default=None, ge=1)
    is_active: bool = True
    is_superuser: bool = False

    @field_validator("nickname", "email", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        return _normalize_optional_text(value)

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        return validate_password_strength(value)

    @field_validator("role_ids")
    @classmethod
    def check_role_ids(cls, value: list[int]) -> list[int]:
        return _unique_positive_ids(value) or []


class UserUpdate(BaseModel):
    """局部更新用户。

    密码不在此模型中，必须走独立的重置密码接口。username/role_ids/is_active/
    is_superuser 显式传 null 会被拒绝；nickname/email 传 null 表示清空。
    service 用 model_dump(exclude_unset=True) 区分“未提交”和“提交为 null”。
    """

    username: str | None = Field(default=None, pattern=USERNAME_PATTERN)
    nickname: str | None = Field(default=None, max_length=50)
    email: EmailStr | None = None
    role_ids: list[int] | None = None
    dept_id: int | None = Field(default=None, ge=1)
    is_active: bool | None = None
    is_superuser: bool | None = None

    @field_validator("nickname", "email", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        return _normalize_optional_text(value)

    @field_validator("role_ids")
    @classmethod
    def check_role_ids(cls, value: list[int] | None) -> list[int] | None:
        return _unique_positive_ids(value)

    @model_validator(mode="after")
    def reject_explicit_null(self) -> "UserUpdate":
        for field in ("username", "role_ids", "is_active", "is_superuser"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} 不能为 null")
        return self


class UserResetPassword(BaseModel):
    """管理员重置密码请求；不接收旧密码，也不在此处返回新密码。"""

    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_new_password(cls, value: str) -> str:
        return validate_password_strength(value)


class UserOut(BaseModel):
    """用户输出模型；绝不包含密码哈希等敏感字段。

    permissions 是扁平化的权限码列表，由 ORM 的 `permission_codes` 属性计算得到，
    因此通过 validation_alias 同时兼容字典入参与 ORM 属性读取。
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    nickname: str | None
    email: EmailStr | None
    is_active: bool
    is_superuser: bool
    must_change_password: bool = False
    password_changed_at: datetime | None = None
    dept_id: int | None = None
    department: DepartmentBrief | None = None
    roles: list[RoleBrief] = Field(default_factory=list)
    permissions: list[str] = Field(
        default_factory=list,
        # ORM 上属性名为 permission_codes，对外字段名保持 permissions
        validation_alias=AliasChoices("permissions", "permission_codes"),
    )
    created_at: datetime
    updated_at: datetime


class UserImportError(BaseModel):
    """导入校验失败的单元格定位与原因；row 为 Excel 中的实际行号。"""

    row: int
    field: str | None = None
    message: str


class UserImportResult(BaseModel):
    """批量导入结果；errors 非空时 created 必为 0（全有或全无）。"""

    total_rows: int
    created: int
    errors: list[UserImportError] = Field(default_factory=list)
