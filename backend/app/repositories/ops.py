"""运维配置数据访问：单行配置读取。"""

from sqlalchemy import select

from app.models.ops import OpsConfig
from app.repositories.base import BaseRepository


class OpsConfigRepository(BaseRepository[OpsConfig]):
    model = OpsConfig

    async def get_config(self) -> OpsConfig | None:
        """读取唯一配置行（按 id 升序第一条）。"""
        stmt = select(OpsConfig).order_by(OpsConfig.id).limit(1)
        return (await self.session.execute(stmt)).scalar_one_or_none()
