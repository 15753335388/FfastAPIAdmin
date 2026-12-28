"""系统配置数据访问：分页筛选与按 key 查询，不提交事务。"""

from sqlalchemy import func, or_, select

from app.models.config import SystemConfig
from app.repositories.base import BaseRepository


class ConfigRepository(BaseRepository[SystemConfig]):
    model = SystemConfig

    async def get_by_id(self, config_id: int) -> SystemConfig | None:
        stmt = select(SystemConfig).where(SystemConfig.id == config_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_by_key(self, key: str) -> SystemConfig | None:
        stmt = select(SystemConfig).where(SystemConfig.key == key)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def key_exists(self, key: str, *, exclude_id: int | None = None) -> bool:
        stmt = select(func.count(SystemConfig.id)).where(SystemConfig.key == key)
        if exclude_id is not None:
            stmt = stmt.where(SystemConfig.id != exclude_id)
        return (await self.session.execute(stmt)).scalar_one() > 0

    async def list_configs(
        self,
        *,
        page: int,
        page_size: int,
        keyword: str | None = None,
        group_name: str | None = None,
    ) -> tuple[list[SystemConfig], int]:
        """按关键字（key/name）与分组分页查询配置。"""
        conditions = []
        if keyword:
            conditions.append(
                or_(
                    SystemConfig.key.contains(keyword, autoescape=True),
                    SystemConfig.name.contains(keyword, autoescape=True),
                )
            )
        if group_name:
            conditions.append(SystemConfig.group_name == group_name)

        total = (
            await self.session.execute(select(func.count(SystemConfig.id)).where(*conditions))
        ).scalar_one()
        stmt = (
            select(SystemConfig)
            .where(*conditions)
            .order_by(SystemConfig.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total

    async def list_public(self) -> list[SystemConfig]:
        stmt = (
            select(SystemConfig).where(SystemConfig.is_public.is_(True)).order_by(SystemConfig.id)
        )
        return list((await self.session.execute(stmt)).scalars().all())
