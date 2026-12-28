"""角色相关请求/响应模型。

输入模型负责格式、长度与空值语义的边界校验；角色是否存在、权限是否可授予、
内置角色保护等业务规则留在 service 层。
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.permission import PermissionOut

# 角色编码供程序识别：小写字母开头，只允许小写字母、数字及 _ : -
ROLE_CODE_PATTERN = r"^[a-z][a-z0-9_:-]{1,49}$"
DataScope = Literal["all", "dept", "dept_and_children", "self"]


def _unique_positive_ids(values: list[int] | None) -> list[int] | None:
    if values is None:
        return None
    if any(value <= 0 for value in values):
        raise ValueError("ID 必须为正整数")
    return list(dict.fromkeys(values))


class RoleBrief(BaseModel):
    """嵌入用户响应中的精简角色信息，避免把权限明细重复展开。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str


class RoleCreate(BaseModel):
    """创建角色；角色名称做去首尾空白，权限 ID 去重并拒绝非正数。"""

    name: str = Field(min_length=1, max_length=50)
    code: str = Field(pattern=ROLE_CODE_PATTERN)
    description: str | None = Field(default=None, max_length=255)
    permission_ids: list[int] = Field(default_factory=list)
    data_scope: DataScope = "self"

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("角色名称不能为空")
        return value

    @field_validator("description", mode="before")
    @classmethod
    def empty_description(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("permission_ids")
    @classmethod
    def check_permission_ids(cls, value: list[int]) -> list[int]:
        return _unique_positive_ids(value) or []


class RoleUpdate(BaseModel):
    """局部更新角色。

    未出现的字段保持不变；name/code/permission_ids 显式传 null 视为非法请求，
    description 允许传 null 以清空描述。可用 model_fields_set 区分“未传”与“传 null”。
    """

    name: str | None = Field(default=None, min_length=1, max_length=50)
    code: str | None = Field(default=None, pattern=ROLE_CODE_PATTERN)
    description: str | None = Field(default=None, max_length=255)
    permission_ids: list[int] | None = None
    data_scope: DataScope | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("角色名称不能为空")
        return value

    @field_validator("description", mode="before")
    @classmethod
    def empty_description(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("permission_ids")
    @classmethod
    def check_permission_ids(cls, value: list[int] | None) -> list[int] | None:
        return _unique_positive_ids(value)

    @model_validator(mode="after")
    def reject_explicit_null(self) -> "RoleUpdate":
        for field in ("name", "code", "permission_ids", "data_scope"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} 不能为 null")
        return self


class RoleOut(BaseModel):
    """角色详情；权限明细需在查询时通过 selectinload 预加载。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    description: str | None
    is_builtin: bool
    data_scope: str
    permissions: list[PermissionOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
