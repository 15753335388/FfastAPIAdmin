"""审计日志服务：登录日志写入与两类日志的分页查询。

登录日志使用独立 Session 写入：登录失败时请求事务会回滚，不能复用请求会话；
写入异常只记录 warning，绝不能影响登录结果。
"""

import logging
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import client_ip_var, request_id_var, user_agent_var
from app.db.session import SessionLocal
from app.models.log import LoginLog
from app.repositories.log import LogRepository
from app.services.login_guard import record_login_failure
from app.utils.masking import sanitize_text
from app.utils.time import to_naive_utc

logger = logging.getLogger("app.audit")


async def record_login_log(
    *,
    username: str,
    success: bool,
    reason: str,
    user_id: int | None = None,
) -> None:
    """独立事务写入一条登录日志；任何异常都不向上抛出。"""
    try:
        async with SessionLocal() as session:
            session.add(
                LoginLog(
                    user_id=user_id,
                    username=sanitize_text(username, 50) or "unknown",
                    success=success,
                    reason=sanitize_text(reason, 100),
                    ip=sanitize_text(client_ip_var.get(), 45),
                    user_agent=sanitize_text(user_agent_var.get(), 255),
                    request_id=sanitize_text(request_id_var.get(), 64),
                )
            )
            await session.commit()
    except Exception:
        logger.warning("写入登录日志失败: username=%s", username, exc_info=True)

    if not success:
        # Redis 限流计数与登录日志并行记录，Redis 异常只降级忽略
        try:
            await record_login_failure(username, client_ip_var.get())
        except Exception:  # noqa: BLE001 - 限流计数失败不能影响登录流程
            logger.debug("记录登录失败计数异常（已忽略）", exc_info=True)


class LogService:
    """日志查询服务；只读，权限检查由路由依赖完成。"""

    def __init__(self, session: AsyncSession) -> None:
        self.logs = LogRepository(session)

    async def list_operations(
        self,
        *,
        page: int,
        page_size: int,
        keyword: str | None = None,
        method: str | None = None,
        success: bool | None = None,
        created_from: datetime | None = None,
        created_to: datetime | None = None,
    ):
        """分页查询操作日志。"""
        return await self.logs.list_operations(
            page=page,
            page_size=page_size,
            keyword=keyword,
            method=method,
            success=success,
            created_from=to_naive_utc(created_from) if created_from else None,
            created_to=to_naive_utc(created_to) if created_to else None,
        )

    async def list_logins(
        self,
        *,
        page: int,
        page_size: int,
        keyword: str | None = None,
        success: bool | None = None,
        created_from: datetime | None = None,
        created_to: datetime | None = None,
    ):
        """分页查询登录日志。"""
        return await self.logs.list_logins(
            page=page,
            page_size=page_size,
            keyword=keyword,
            success=success,
            created_from=to_naive_utc(created_from) if created_from else None,
            created_to=to_naive_utc(created_to) if created_to else None,
        )
