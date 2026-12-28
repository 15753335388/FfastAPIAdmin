"""菜单请求/响应模型。"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MenuType = Literal["dir", "menu", "button"]

_PATH_PATTERN = r"^/[A-Za-z0-9_/-]{1,199}$"
_COMPONENT_PATTERN = r"^[A-Za-z0-9_/-]{1,100}$"
_PERMISSION_PATTERN = r"^[a-z][a-z0-9_:-]{1,99}$"
_ICON_PATTERN = r"^[A-Za-z][A-Za-z0-9]{0,49}$"


def _normalize_optional_text(value: object) -> object:
    if isinstance(value, str):
        return value.strip() or None
    return value


class MenuCreate(BaseModel):
    parent_id: int | None = Field(default=None, ge=1)
    name: str = Field(min_length=1, max_length=50)
    type: MenuType
    path: str | None = Field(default=None, pattern=_PATH_PATTERN)
    component: str | None = Field(default=None, pattern=_COMPONENT_PATTERN)
    permission_code: str | None = Field(default=None, pattern=_PERMISSION_PATTERN)
    icon: str | None = Field(default=None, pattern=_ICON_PATTERN)
    sort: int = Field(default=0, ge=0, le=999999)
    is_enabled: bool = True
    is_visible: bool = True
    description: str | None = Field(default=None, max_length=255)

    @field_validator("path", "component", "permission_code", "icon", "description", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        return _normalize_optional_text(value)


class MenuUpdate(BaseModel):
    parent_id: int | None = Field(default=None, ge=1)
    name: str | None = Field(default=None, min_length=1, max_length=50)
    type: MenuType | None = None
    path: str | None = Field(default=None, pattern=_PATH_PATTERN)
    component: str | None = Field(default=None, pattern=_COMPONENT_PATTERN)
    permission_code: str | None = Field(default=None, pattern=_PERMISSION_PATTERN)
    icon: str | None = Field(default=None, pattern=_ICON_PATTERN)
    sort: int | None = Field(default=None, ge=0, le=999999)
    is_enabled: bool | None = None
    is_visible: bool | None = None
    description: str | None = Field(default=None, max_length=255)

    @field_validator("path", "component", "permission_code", "icon", "description", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        return _normalize_optional_text(value)

    @model_validator(mode="after")
    def reject_explicit_null(self) -> "MenuUpdate":
        for field in ("name", "type", "sort", "is_enabled", "is_visible"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} 不能为 null")
        return self


class MenuOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    parent_id: int | None
    name: str
    type: str
    path: str | None
    component: str | None
    permission_code: str | None
    icon: str | None
    sort: int
    is_enabled: bool
    is_visible: bool
    is_builtin: bool
    description: str | None
    children: list["MenuOut"] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def sort_children(self) -> "MenuOut":
        self.children = sorted(self.children, key=lambda item: (item.sort, item.id))
        return self
