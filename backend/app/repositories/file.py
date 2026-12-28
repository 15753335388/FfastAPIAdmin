"""文件元数据数据访问。

只负责查询与删除语句，不提交事务；物理文件操作由 service 与 storage 协作完成。
"""

from datetime import datetime

from sqlalchemy import delete, func, select

from app.models.file import FileRecord
from app.repositories.base import BaseRepository


class FileRepository(BaseRepository[FileRecord]):
    model = FileRecord

    async def get_by_id(self, file_id: int) -> FileRecord | None:
        stmt = select(FileRecord).where(FileRecord.id == file_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list(
        self,
        *,
        page: int,
        page_size: int,
        keyword: str | None = None,
        content_type: str | None = None,
        biz_type: str | None = None,
        created_from: datetime | None = None,
        created_to: datetime | None = None,
    ) -> tuple[list[FileRecord], int]:
        """按条件分页查询文件，返回 (当前页数据, 总数)。"""
        conditions = []
        if keyword:
            # 转义 LIKE 通配符，用户输入的 % 和 _ 按字面量匹配
            conditions.append(FileRecord.original_name.contains(keyword, autoescape=True))
        if content_type:
            conditions.append(FileRecord.content_type == content_type)
        if biz_type:
            conditions.append(FileRecord.biz_type == biz_type)
        if created_from is not None:
            conditions.append(FileRecord.created_at >= created_from)
        if created_to is not None:
            conditions.append(FileRecord.created_at <= created_to)

        total_stmt = select(func.count(FileRecord.id)).where(*conditions)
        total = (await self.session.execute(total_stmt)).scalar_one()

        stmt = (
            select(FileRecord)
            .where(*conditions)
            .order_by(FileRecord.created_at.desc(), FileRecord.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total

    async def delete_by_id(self, file_id: int) -> int:
        """按 ID 删除并返回受影响行数，供 service 识别并发删除。"""
        result = await self.session.execute(delete(FileRecord).where(FileRecord.id == file_id))
        return result.rowcount or 0
