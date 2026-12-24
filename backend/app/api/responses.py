"""成功响应构造工具；错误响应统一由 app.core.exceptions 生成。"""

from typing import TypeVar

from fastapi import Request

from app.schemas.common import ApiResponse

T = TypeVar("T")


def success(data: T, request: Request, message: str = "success") -> ApiResponse[T]:
    """包装业务数据，并自动带上当前请求的 request_id。"""
    return ApiResponse(
        code=0,
        message=message,
        data=data,
        request_id=getattr(request.state, "request_id", None),
    )
