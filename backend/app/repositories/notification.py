"""站内通知数据访问：按收件人查询、未读数统计与已读/删除更新。"""

from sqlalchemy import delete, func, select, update

from app.models.notification import Notification
from app.repositories.base import BaseRepository
from app.utils.time import utcnow


class NotificationRepository(BaseRepository[Notification]):
    model = Notification

    async def list_mine(
        self,
        *,
        user_id: int,
        page: int,
        page_size: int,
        is_read: bool | None = None,
    ) -> tuple[list[Notification], int]:
        conditions = [Notification.user_id == user_id]
        if is_read is not None:
            conditions.append(Notification.is_read.is_(is_read))

        total = (
            await self.session.execute(select(func.count(Notification.id)).where(*conditions))
        ).scalar_one()
        stmt = (
            select(Notification)
            .where(*conditions)
            .order_by(Notification.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total

    async def unread_count(self, user_id: int) -> int:
        stmt = select(func.count(Notification.id)).where(
            Notification.user_id == user_id,
            Notification.is_read.is_(False),
        )
        return (await self.session.execute(stmt)).scalar_one()

    async def get_mine(self, notification_id: int, user_id: int) -> Notification | None:
        stmt = select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user_id,
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def mark_all_read(self, user_id: int) -> int:
        """把某用户的全部未读通知标记为已读，返回本次更新行数。"""
        result = await self.session.execute(
            update(Notification)
            .where(
                Notification.user_id == user_id,
                Notification.is_read.is_(False),
            )
            .values(is_read=True, read_at=utcnow())
        )
        return result.rowcount or 0

    async def delete_mine(self, notification_id: int) -> None:
        await self.session.execute(delete(Notification).where(Notification.id == notification_id))
