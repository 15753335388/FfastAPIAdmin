"""service 层复用的事务与授权校验工具。"""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, ErrorCode
from app.models.user import User


async def commit_or_conflict(session: AsyncSession, message: str) -> None:
    """提交事务，并把数据库唯一约束等并发冲突转换为 409 业务异常。

    前置唯一性查询只能改善提示，最终一致性仍依赖数据库约束，因此每个写方法
    在 commit 时都要经过这里兜底。
    """
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError(ErrorCode.CONFLICT, message, status_code=409) from exc


def ensure_permissions_cover(actor: User, required_codes: set[str], action: str) -> None:
    """非超级管理员不能分配/操作超出自身权限范围的内容，避免借授权提权。

    required_codes 是本次操作将涉及的权限集合（例如目标角色包含的权限）。
    """
    if actor.is_superuser:
        return
    missing = required_codes - set(actor.permission_codes)
    if missing:
        raise AppError(
            ErrorCode.FORBIDDEN,
            f"不能{action}：其中包含当前账号不具备的权限",
            status_code=403,
        )
