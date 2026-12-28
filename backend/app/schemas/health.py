"""健康检查输出模型。"""

from pydantic import BaseModel


class HealthOut(BaseModel):
    """各依赖项的检查结果；当前仅在数据库可用时返回成功。"""

    status: str
    database: str
    redis: str = "disabled"
