"""业务异常与全局异常处理器。

约定：HTTP 状态码表达传输/语义结果，`code` 表达稳定的业务错误码（通常为
HTTP 状态码 × 100 + 序号），客户端只需判断 `code`。所有错误响应保持与成功响应
一致的字段集合，并携带 request_id 便于排查。
"""

from enum import IntEnum
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import get_settings


class ErrorCode(IntEnum):
    """全局业务错误码；新增错误时在此登记，避免散落魔法数字。"""

    BAD_REQUEST = 40000
    CAPTCHA_INVALID = 40001
    UNAUTHORIZED = 40100
    INVALID_CREDENTIALS = 40101
    TOKEN_INVALID = 40102
    FORBIDDEN = 40300
    ACCOUNT_DISABLED = 40301
    PASSWORD_CHANGE_REQUIRED = 40302
    NOT_FOUND = 40400
    CONFLICT = 40900
    FILE_CONTENT_MISSING = 41000
    FILE_TOO_LARGE = 41300
    FILE_TYPE_NOT_ALLOWED = 41500
    VALIDATION_ERROR = 42200
    ACCOUNT_LOCKED = 42300
    RATE_LIMITED = 42900
    INTERNAL_ERROR = 50000
    SERVICE_UNAVAILABLE = 50300
    FILE_STORAGE_ERROR = 50700


class AppError(Exception):
    """可预期的业务异常，由全局处理器转换为统一响应。

    service 层只抛出该异常来表达“规则不允许”，不直接构造 HTTP 响应；
    `status_code` 决定 HTTP 状态，`code` 决定业务错误码。
    """

    def __init__(
        self,
        code: ErrorCode,
        message: str,
        *,
        status_code: int = 400,
        data: Any = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.data = data
        self.headers = headers


def _request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def _error_content(request: Request, code: int, message: str, data: Any = None) -> dict[str, Any]:
    return {
        "code": int(code),
        "message": message,
        "data": jsonable_encoder(data),
        "request_id": _request_id(request),
    }


async def _app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=_error_content(request, exc.code, exc.message, exc.data),
        headers=exc.headers,
    )


async def _validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """把 Pydantic/FastAPI 的校验错误裁剪为客户端可用且不含异常对象的稳定结构。"""
    errors = [
        {
            "field": ".".join(str(part) for part in error["loc"]),
            "message": error["msg"],
            "type": error["type"],
        }
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content=_error_content(
            request,
            ErrorCode.VALIDATION_ERROR,
            "请求参数校验失败",
            {"errors": errors},
        ),
    )


async def _http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    messages = {
        404: "请求的资源不存在",
        405: "请求方法不被允许",
    }
    detail = messages.get(exc.status_code)
    if detail is None:
        detail = exc.detail if isinstance(exc.detail, str) else "请求处理失败"
    return JSONResponse(
        status_code=exc.status_code,
        content=_error_content(request, exc.status_code * 100, detail),
        headers=getattr(exc, "headers", None),
    )


async def _integrity_error_handler(request: Request, exc: IntegrityError) -> JSONResponse:
    """兜底处理未被 service 转换的数据库约束冲突，避免暴露 SQL 细节。"""
    return JSONResponse(
        status_code=409,
        content=_error_content(
            request, ErrorCode.CONFLICT, "数据已存在或仍被其他记录引用，请检查后重试"
        ),
    )


async def _unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    import logging

    logger = logging.getLogger(__name__)
    logger.exception(
        "未处理异常: %s %s",
        request.method,
        request.url.path,
        extra={"request_id": _request_id(request)},
    )
    data = None
    if get_settings().debug:
        data = {"detail": f"{type(exc).__name__}: {exc}"}
    return JSONResponse(
        status_code=500,
        content=_error_content(request, ErrorCode.INTERNAL_ERROR, "服务器内部错误", data),
    )


def register_exception_handlers(app: FastAPI) -> None:
    """注册全部异常处理器；更具体的异常类型由 FastAPI 优先匹配。"""
    app.add_exception_handler(AppError, _app_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, _http_error_handler)
    app.add_exception_handler(IntegrityError, _integrity_error_handler)
    app.add_exception_handler(Exception, _unhandled_error_handler)
