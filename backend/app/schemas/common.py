"""通用响应模型，供所有路由通过 response_model 声明出参结构。"""

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    """统一响应信封。

    成功时 code=0；失败时由全局异常处理器生成同结构响应，data 可能承载错误明细。
    request_id 与响应头 X-Request-ID 一致，用于串联访问日志与异常日志。
    """

    model_config = ConfigDict(from_attributes=True)

    code: int = 0
    message: str = "success"
    data: T | None = None
    request_id: str | None = None


class PageResult(BaseModel, Generic[T]):
    """分页数据结构；total 为满足筛选条件的总数，而非当前页数量。"""

    items: list[T]
    total: int
    page: int
    page_size: int
