"""组织架构（部门）请求/响应模型。"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DEPARTMENT_CODE_PATTERN = r"^[A-Za-z][A-Za-z0-9_-]{1,49}$"


def _normalize_optional_text(value: object) -> object:
    if isinstance(value, str):
        return value.strip() or None
    return value


class DepartmentBrief(BaseModel):
    """嵌入用户响应的精简部门信息。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class DepartmentCreate(BaseModel):
    parent_id: int | None = Field(default=None, ge=1)
    name: str = Field(min_length=1, max_length=100)
    code: str = Field(pattern=DEPARTMENT_CODE_PATTERN)
    sort: int = Field(default=0, ge=0, le=999999)
    leader: str | None = Field(default=None, max_length=50)
    phone: str | None = Field(default=None, max_length=30)
    is_enabled: bool = True
    description: str | None = Field(default=None, max_length=255)

    @field_validator("leader", "phone", "description", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        return _normalize_optional_text(value)


class DepartmentUpdate(BaseModel):
    """局部更新部门；parent_id 显式传 null 表示移到顶级部门。"""

    parent_id: int | None = Field(default=None, ge=1)
    name: str | None = Field(default=None, min_length=1, max_length=100)
    code: str | None = Field(default=None, pattern=DEPARTMENT_CODE_PATTERN)
    sort: int | None = Field(default=None, ge=0, le=999999)
    leader: str | None = Field(default=None, max_length=50)
    phone: str | None = Field(default=None, max_length=30)
    is_enabled: bool | None = None
    description: str | None = Field(default=None, max_length=255)

    @field_validator("leader", "phone", "description", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        return _normalize_optional_text(value)

    @model_validator(mode="after")
    def reject_explicit_null(self) -> "DepartmentUpdate":
        for field in ("name", "code", "sort", "is_enabled"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} 不能为 null")
        return self


class DepartmentOut(BaseModel):
    """部门树节点。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    parent_id: int | None
    name: str
    code: str
    sort: int
    leader: str | None
    phone: str | None
    is_enabled: bool
    description: str | None
    children: list["DepartmentOut"] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def sort_children(self) -> "DepartmentOut":
        self.children = sorted(self.children, key=lambda item: (item.sort, item.id))
        return self


class DepartmentOptionOut(BaseModel):
    """扁平部门选项，供用户表单下拉选择。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    parent_id: int | None
