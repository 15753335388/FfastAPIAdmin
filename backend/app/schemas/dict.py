"""数据字典请求/响应模型。"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DICT_CODE_PATTERN = r"^[a-z][a-z0-9_:-]{1,49}$"
TAG_TYPE_PATTERN = r"^(primary|success|warning|danger|info)$"


def _normalize_optional_text(value: object) -> object:
    if isinstance(value, str):
        return value.strip() or None
    return value


class DictTypeCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    code: str = Field(pattern=DICT_CODE_PATTERN)
    description: str | None = Field(default=None, max_length=255)
    is_enabled: bool = True

    @field_validator("description", mode="before")
    @classmethod
    def normalize_description(cls, value: object) -> object:
        return _normalize_optional_text(value)


class DictTypeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    code: str | None = Field(default=None, pattern=DICT_CODE_PATTERN)
    description: str | None = Field(default=None, max_length=255)
    is_enabled: bool | None = None

    @field_validator("description", mode="before")
    @classmethod
    def normalize_description(cls, value: object) -> object:
        return _normalize_optional_text(value)

    @model_validator(mode="after")
    def reject_explicit_null(self) -> "DictTypeUpdate":
        for field in ("name", "code", "is_enabled"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} 不能为 null")
        return self


class DictItemCreate(BaseModel):
    label: str = Field(min_length=1, max_length=100)
    value: str = Field(min_length=1, max_length=100)
    sort: int = 0
    is_enabled: bool = True
    tag_type: str | None = Field(default=None, pattern=TAG_TYPE_PATTERN)
    description: str | None = Field(default=None, max_length=255)

    @field_validator("tag_type", "description", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        return _normalize_optional_text(value)


class DictItemUpdate(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=100)
    value: str | None = Field(default=None, min_length=1, max_length=100)
    sort: int | None = None
    is_enabled: bool | None = None
    tag_type: str | None = Field(default=None, pattern=TAG_TYPE_PATTERN)
    description: str | None = Field(default=None, max_length=255)

    @field_validator("tag_type", "description", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        return _normalize_optional_text(value)

    @model_validator(mode="after")
    def reject_explicit_null(self) -> "DictItemUpdate":
        for field in ("label", "value", "sort", "is_enabled"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} 不能为 null")
        return self


class DictItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    dict_type_id: int
    label: str
    value: str
    sort: int
    is_enabled: bool
    tag_type: str | None
    description: str | None
    created_at: datetime
    updated_at: datetime


class DictTypeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    description: str | None
    is_enabled: bool
    items: list[DictItemOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def sort_items(self) -> "DictTypeOut":
        """详情/列表中的字典项统一按 sort、id 升序展示。"""
        self.items = sorted(self.items, key=lambda item: (item.sort, item.id))
        return self
