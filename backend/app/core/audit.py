"""操作日志中间件：采集写请求的用户、动作、结果、耗时与脱敏摘要。

采用纯 ASGI 实现，只记录 `/api/v1` 下的写方法（POST/PUT/PATCH/DELETE），
登录/刷新与健康检查由各自机制处理。日志写入使用独立 Session，任何失败都
只记录 warning，不影响业务响应；请求体只在应用实际读取时 tee 缓存，且仅限
小体积 JSON，避免影响 multipart 上传与流式请求。
"""

import logging
import time

from sqlalchemy import select
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import client_ip_var, request_id_var, user_agent_var
from app.core.security import decode_token
from app.db.session import SessionLocal
from app.models.log import OperationLog
from app.models.user import User
from app.utils.masking import build_request_summary, sanitize_text

logger = logging.getLogger("app.audit")

_MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_MAX_CAPTURE_BYTES = 4096


class _RequestBodyCapture:
    """在不预读的前提下缓存请求体：应用读取多少就缓存多少，超限后停止缓存。"""

    def __init__(self, receive: Receive, limit: int) -> None:
        self.receive = receive
        self.limit = limit
        self.buffer = bytearray()
        self.truncated = False

    async def __call__(self) -> Message:
        message = await self.receive()
        if message["type"] == "http.request" and not self.truncated:
            body = message.get("body", b"")
            remaining = self.limit - len(self.buffer)
            if len(body) <= remaining:
                self.buffer.extend(body)
            else:
                if remaining > 0:
                    self.buffer.extend(body[:remaining])
                self.truncated = True
        return message


def _actor_from_scope(scope: Scope) -> tuple[int | None, str | None]:
    """优先使用认证依赖写入的用户快照，失败时尝试从 Bearer 令牌解析用户 ID。"""
    state = scope.get("state") or {}
    actor = state.get("audit_actor")
    if actor:
        return actor

    authorization = Headers(scope=scope).get("authorization", "")
    if authorization.lower().startswith("bearer "):
        try:
            payload = decode_token(authorization[7:].strip(), "access")
            return payload.user_id, None
        except AppError:
            return None, None
    return None, None


def _route_meta(scope: Scope, method: str, path: str) -> tuple[str, str]:
    """从路由元数据提取动作与资源名；404/405 等无路由时回退到路径信息。"""
    route = scope.get("route")
    action = getattr(route, "summary", None) or f"{method} {path}"
    tags = getattr(route, "tags", None) or []
    resource = tags[0] if tags else path.rstrip("/").rsplit("/", 1)[-1]
    return action, resource


class OperationLogMiddleware:
    """在响应完成后写入操作日志的纯 ASGI 中间件。"""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope.get("method", "")
        path = scope.get("path", "")
        prefix = get_settings().api_v1_prefix.rstrip("/")
        excluded = {
            f"{prefix}/health",
            f"{prefix}/auth/login",
            f"{prefix}/auth/refresh",
        }
        if method not in _MUTATING_METHODS or not path.startswith(f"{prefix}/") or path in excluded:
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        content_type = headers.get("content-type", "")
        base_type = content_type.split(";", 1)[0].strip().lower()
        content_length = headers.get("content-length")
        can_capture = (
            (base_type == "application/json" or base_type.endswith("+json"))
            and content_length is not None
            and content_length.isdigit()
            and int(content_length) <= _MAX_CAPTURE_BYTES
            and not headers.get("content-encoding")
        )
        capture = _RequestBodyCapture(receive, _MAX_CAPTURE_BYTES) if can_capture else None
        receive_wrapper = capture if capture is not None else receive

        started_at = time.perf_counter()
        status_code = 500
        response_started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code, response_started
            if message["type"] == "http.response.start":
                status_code = message["status"]
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive_wrapper, send_wrapper)
        except Exception:
            if not response_started:
                status_code = 500
            raise
        finally:
            duration_ms = int((time.perf_counter() - started_at) * 1000)
            await self._write_log(
                scope=scope,
                method=method,
                path=path,
                status_code=status_code,
                duration_ms=duration_ms,
                query_string=scope.get("query_string", b"").decode("latin-1"),
                content_type=content_type,
                body=bytes(capture.buffer) if capture is not None else b"",
            )

    async def _write_log(
        self,
        *,
        scope: Scope,
        method: str,
        path: str,
        status_code: int,
        duration_ms: int,
        query_string: str,
        content_type: str,
        body: bytes,
    ) -> None:
        try:
            user_id, username = _actor_from_scope(scope)
            action, resource = _route_meta(scope, method, path)
            summary = build_request_summary(
                query_string=query_string, content_type=content_type, body=body
            )
            async with SessionLocal() as session:
                # 认证依赖未执行（如 422）但令牌有效时，补查一次用户名快照
                if username is None and user_id is not None:
                    username = (
                        await session.execute(select(User.username).where(User.id == user_id))
                    ).scalar_one_or_none()
                session.add(
                    OperationLog(
                        user_id=user_id,
                        username=sanitize_text(username, 50) or None,
                        method=method[:10],
                        path=sanitize_text(path, 255),
                        action=sanitize_text(action, 100),
                        resource=sanitize_text(resource, 50),
                        status_code=status_code,
                        success=200 <= status_code < 400,
                        duration_ms=duration_ms,
                        ip=sanitize_text(client_ip_var.get(), 45),
                        user_agent=sanitize_text(user_agent_var.get(), 255),
                        request_id=sanitize_text(request_id_var.get(), 64),
                        summary=summary,
                    )
                )
                await session.commit()
        except Exception:
            logger.warning("写入操作日志失败: %s %s", method, path, exc_info=True)
