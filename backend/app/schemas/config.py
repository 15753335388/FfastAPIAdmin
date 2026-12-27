"""系统配置请求/响应模型。"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CONFIG_KEY_PATTERN = r"^[a-z][a-z0-9_.-]{1,99}$"
ConfigValueType = Literal["string", "number", "boolean", "json"]


def _normalize_optional_text(value: object) -> object:
    if isinstance(value, str):
        return value.strip() or None
    return value


class ConfigCreate(BaseModel):
    """创建配置；value 的语义由 value_type 决定，具体校验在 service 完成。"""

    key: str = Field(pattern=CONFIG_KEY_PATTERN)
    name: str = Field(min_length=1, max_length=100)
    value: str = Field(default="", max_length=1000)
    value_type: ConfigValueType = "string"
    group_name: str = Field(default="general", min_length=1, max_length=50)
    description: str | None = Field(default=None, max_length=255)
    is_public: bool = False

    @field_validator("description", mode="before")
    @classmethod
    def normalize_description(cls, value: object) -> object:
        return _normalize_optional_text(value)


class ConfigUpdate(BaseModel):
    """局部更新配置；key 不可修改，内置标记由系统维护。"""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    value: str | None = Field(default=None, max_length=1000)
    value_type: ConfigValueType | None = None
    group_name: str | None = Field(default=None, min_length=1, max_length=50)
    description: str | None = Field(default=None, max_length=255)
    is_public: bool | None = None

    @field_validator("description", mode="before")
    @classmethod
    def normalize_description(cls, value: object) -> object:
        return _normalize_optional_text(value)

    @model_validator(mode="after")
    def reject_explicit_null(self) -> "ConfigUpdate":
        for field in ("name", "value", "value_type", "group_name", "is_public"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} 不能为 null")
        return self


class ConfigOut(BaseModel):
    """配置输出模型。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    key: str
    name: str
    value: str
    value_type: str
    group_name: str
    description: str | None
    is_builtin: bool
    is_public: bool
    created_at: datetime
    updated_at: datetime
