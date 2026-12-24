"""仓储层公共基类。

Repository 只负责把查询/写入动作翻译为 SQLAlchemy 语句，不提交事务，
也不做权限判断；事务边界由 service 统一控制。
"""

from typing import Generic, TypeVar

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import Base

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository(Generic[ModelT]):
    """持有当前请求的 AsyncSession，为子类提供最基础的增删入口。"""

    model: type[ModelT]

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, instance: ModelT) -> ModelT:
        """加入会话但不立即 flush，由 service 在完整业务校验后统一提交。"""
        self.session.add(instance)
        return instance

    async def delete(self, instance: ModelT) -> None:
        """按 ORM 实例删除；涉及关联表的模型在子类中用 Core DELETE 利用数据库级联。"""
        await self.session.delete(instance)
