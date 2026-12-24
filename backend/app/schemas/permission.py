"""权限项输出模型。"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class PermissionOut(BaseModel):
    """对外暴露的权限项；`code` 可直接用于前端按钮/菜单能力判断。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    description: str | None
    created_at: datetime
    updated_at: datetime
