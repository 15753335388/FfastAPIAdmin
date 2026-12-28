"""异步任务响应模型。"""

import json
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator


class TaskOut(BaseModel):
    """任务列表/详情输出；payload 以 JSON 对象返回，便于前端展示。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    task_type: str
    status: str
    payload: dict[str, Any]
    attempts: int
    max_attempts: int
    result: str | None
    last_error: str | None
    created_by_id: int | None
    created_by_username: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @field_validator("payload", mode="before")
    @classmethod
    def parse_payload(cls, value: object) -> dict[str, Any]:
        if isinstance(value, dict):
            return value
        if not value:
            return {}
        try:
            parsed = json.loads(str(value))
        except (TypeError, ValueError):
            return {"raw": str(value)}
        return parsed if isinstance(parsed, dict) else {"value": parsed}
