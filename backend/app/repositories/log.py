"""审计日志数据访问：只读分页查询，不提交事务。"""

from datetime import datetime

from sqlalchemy import func, or_, select

from app.models.log import LoginLog, OperationLog
from app.repositories.base import BaseRepository


class LogRepository(BaseRepository[OperationLog]):
    model = OperationLog

    async def count_recent_failures(self, *, username: str, ip: str, since: datetime) -> int:
        """统计时间窗口内与用户名或 IP 相关的失败登录次数，用于限流与验证码判定。"""
        stmt = select(func.count(LoginLog.id)).where(
            LoginLog.success.is_(False),
            LoginLog.created_at >= since,
            or_(LoginLog.username == username, LoginLog.ip == ip),
        )
        return (await self.session.execute(stmt)).scalar_one()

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
    ) -> tuple[list[OperationLog], int]:
        """按条件分页查询操作日志，返回 (当前页数据, 总数)。"""
        conditions = []
        if keyword:
            conditions.append(
                or_(
                    OperationLog.username.contains(keyword, autoescape=True),
                    OperationLog.path.contains(keyword, autoescape=True),
                    OperationLog.action.contains(keyword, autoescape=True),
                )
            )
        if method:
            conditions.append(OperationLog.method == method.upper())
        if success is not None:
            conditions.append(OperationLog.success.is_(success))
        if created_from is not None:
            conditions.append(OperationLog.created_at >= created_from)
        if created_to is not None:
            conditions.append(OperationLog.created_at <= created_to)

        total = (
            await self.session.execute(select(func.count(OperationLog.id)).where(*conditions))
        ).scalar_one()
        stmt = (
            select(OperationLog)
            .where(*conditions)
            .order_by(OperationLog.created_at.desc(), OperationLog.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total

    async def list_logins(
        self,
        *,
        page: int,
        page_size: int,
        keyword: str | None = None,
        success: bool | None = None,
        created_from: datetime | None = None,
        created_to: datetime | None = None,
    ) -> tuple[list[LoginLog], int]:
        """按条件分页查询登录日志，返回 (当前页数据, 总数)。"""
        conditions = []
        if keyword:
            conditions.append(
                or_(
                    LoginLog.username.contains(keyword, autoescape=True),
                    LoginLog.ip.contains(keyword, autoescape=True),
                )
            )
        if success is not None:
            conditions.append(LoginLog.success.is_(success))
        if created_from is not None:
            conditions.append(LoginLog.created_at >= created_from)
        if created_to is not None:
            conditions.append(LoginLog.created_at <= created_to)

        total = (
            await self.session.execute(select(func.count(LoginLog.id)).where(*conditions))
        ).scalar_one()
        stmt = (
            select(LoginLog)
            .where(*conditions)
            .order_by(LoginLog.created_at.desc(), LoginLog.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total
