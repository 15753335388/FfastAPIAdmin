"""部署历史数据访问：分页查询与按 GitHub 运行 ID 去重。"""

from sqlalchemy import func, select

from app.models.ops import DeployRecord
from app.repositories.base import BaseRepository


class DeployRecordRepository(BaseRepository[DeployRecord]):
    model = DeployRecord

    async def get_by_id(self, record_id: int) -> DeployRecord | None:
        stmt = (
            select(DeployRecord)
            .where(DeployRecord.id == record_id)
            .execution_options(populate_existing=True)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_page(self, *, page: int, page_size: int) -> tuple[list[DeployRecord], int]:
        total = (await self.session.execute(select(func.count(DeployRecord.id)))).scalar_one()
        stmt = (
            select(DeployRecord)
            .order_by(DeployRecord.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total

    async def list_with_run_ids(self) -> list[DeployRecord]:
        stmt = (
            select(DeployRecord)
            .where(DeployRecord.workflow_run_id.is_not(None))
            .order_by(DeployRecord.id.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())
