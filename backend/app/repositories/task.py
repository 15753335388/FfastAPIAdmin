"""异步任务数据访问：分页筛选与按 ID 查询。"""

from datetime import datetime

from sqlalchemy import func, or_, select

from app.models.task import Task
from app.repositories.base import BaseRepository


class TaskRepository(BaseRepository[Task]):
    model = Task

    async def get_by_id(self, task_id: int) -> Task | None:
        stmt = select(Task).where(Task.id == task_id).execution_options(populate_existing=True)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list(
        self,
        *,
        page: int,
        page_size: int,
        status: str | None = None,
        task_type: str | None = None,
        keyword: str | None = None,
        created_from: datetime | None = None,
        created_to: datetime | None = None,
    ) -> tuple[list[Task], int]:
        """分页查询任务；keyword 匹配任务类型或创建人用户名，按 id 倒序。"""
        conditions = []
        if status:
            conditions.append(Task.status == status)
        if task_type:
            conditions.append(Task.task_type == task_type)
        if keyword:
            conditions.append(
                or_(
                    Task.task_type.contains(keyword, autoescape=True),
                    Task.created_by_username.contains(keyword, autoescape=True),
                )
            )
        if created_from is not None:
            conditions.append(Task.created_at >= created_from)
        if created_to is not None:
            conditions.append(Task.created_at <= created_to)

        total = (
            await self.session.execute(select(func.count(Task.id)).where(*conditions))
        ).scalar_one()
        stmt = (
            select(Task)
            .where(*conditions)
            .order_by(Task.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total
