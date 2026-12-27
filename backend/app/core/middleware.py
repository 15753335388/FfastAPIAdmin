"""HTTP 请求上下文中间件：生成/透传 request_id，并在响应结束时记录访问日志。

采用纯 ASGI 中间件而非 BaseHTTPMiddleware，避免后者包装响应体带来的流式响应
缓冲与 ContextVar 传播问题。
"""

import logging
import re
import time
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import (
    REQUEST_ID_HEADER,
    client_ip_var,
    request_id_var,
    user_agent_var,
)

logger = logging.getLogger("app.access")
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")


def _client_ip(scope: Scope, headers: Headers) -> str:
    """优先取反向代理写入的 X-Forwarded-For 首项，否则使用 TCP 对端地址。"""
    forwarded = headers.get("x-forwarded-for")
    if forwarded:
        return _CONTROL_CHARS_RE.sub("", forwarded.split(",")[0]).strip()[:45]
    client = scope.get("client")
    return client[0][:45] if client else ""


def _user_agent(headers: Headers) -> str:
    return _CONTROL_CHARS_RE.sub("", headers.get("user-agent", "")).strip()[:255]


class RequestContextMiddleware:
    """为每个 HTTP 请求注入 request_id，并输出访问日志。

    调用方传入的 X-Request-ID 必须满足安全字符集与长度限制才被复用，否则
    服务端生成新值，防止日志注入或超长请求头污染日志。
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming_id = Headers(scope=scope).get(REQUEST_ID_HEADER)
        request_id = (
            incoming_id if incoming_id and _REQUEST_ID_RE.fullmatch(incoming_id) else uuid4().hex
        )
        scope.setdefault("state", {})["request_id"] = request_id
        headers = Headers(scope=scope)
        client_ip = _client_ip(scope, headers)
        user_agent = _user_agent(headers)
        token = request_id_var.set(request_id)
        ip_token = client_ip_var.set(client_ip)
        ua_token = user_agent_var.set(user_agent)

        method = scope.get("method", "-")
        path = scope.get("path", "-")
        started_at = time.perf_counter()
        status_code = 500
        completed = False

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code, completed
            # 在响应头发出前写入 request_id，保证正常与业务错误响应都能回传
            if message["type"] == "http.response.start":
                status_code = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)
            # 流式响应可能分多帧发送，仅在最后一帧记录一次访问日志
            if message["type"] == "http.response.body" and not message.get("more_body", False):
                completed = True
                elapsed_ms = (time.perf_counter() - started_at) * 1000
                logger.info(
                    "%s %s -> %s (%.1fms)",
                    method,
                    path,
                    status_code,
                    elapsed_ms,
                    extra={"request_id": request_id},
                )

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            if not completed:
                elapsed_ms = (time.perf_counter() - started_at) * 1000
                logger.info(
                    "%s %s -> 500 (%.1fms)",
                    method,
                    path,
                    elapsed_ms,
                    extra={"request_id": request_id},
                )
            raise
        finally:
            user_agent_var.reset(ua_token)
            client_ip_var.reset(ip_token)
            request_id_var.reset(token)
