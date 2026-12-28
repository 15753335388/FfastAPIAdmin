"""异步任务业务服务：入队、派发、查询与手动重试。

- 入队（`enqueue_in_session`）只在当前事务插入 `sys_task` 行，与业务数据一起提交；
- 派发（`dispatch_task`）在提交之后把任务交给 Celery；broker 不可用时任务标记失败
  并保留错误，可在任务管理页手动重试；
- 本地开发/测试通过 `CELERY_TASK_ALWAYS_EAGER=true` 跳过 broker，在当前事件循环直接执行。
"""

import json
import logging

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError, ErrorCode
from app.core.lock import distributed_lock
from app.db.session import SessionLocal
from app.models.task import Task, TaskStatus
from app.models.user import User
from app.repositories.task import TaskRepository
from app.services.common import commit_or_conflict
from app.services.task_runner import run_task_attempt
from app.utils.time import utcnow

logger = logging.getLogger(__name__)

TASK_EXECUTE_NAME = "app.worker.tasks.execute_task"


class TaskService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.tasks = TaskRepository(session)

    def enqueue_in_session(
        self,
        *,
        task_type: str,
        payload: dict,
        actor: User | None = None,
    ) -> Task:
        """在当前会话新增待执行任务（不提交），由调用方与业务数据一起 commit。"""
        task = Task(
            task_type=task_type,
            status=TaskStatus.PENDING,
            payload=json.dumps(payload, ensure_ascii=False),
            attempts=0,
            max_attempts=get_settings().celery_task_max_attempts,
            created_by_id=actor.id if actor else None,
            created_by_username=actor.username if actor else None,
        )
        self.session.add(task)
        return task

    async def dispatch_task(self, task_id: int) -> bool:
        """派发任务：eager 模式直接执行；否则发送到 Celery。返回是否成功交给队列。"""
        settings = get_settings()
        if settings.celery_task_always_eager:
            # 在当前事件循环内循环执行直到成功或重试耗尽，不依赖 broker
            while True:
                should_retry, _ = await run_task_attempt(task_id, SessionLocal)
                if not should_retry:
                    break
            return True

        try:
            # 延迟导入，eager 模式与测试无需初始化 Celery 客户端
            from app.worker.celery_app import celery_app

            celery_app.send_task(TASK_EXECUTE_NAME, args=[task_id])
        except Exception as exc:
            logger.warning("任务 %s 入队失败：%s", task_id, exc)
            await self._mark_dispatch_failed(task_id, exc)
            return False
        return True

    async def _mark_dispatch_failed(self, task_id: int, exc: Exception) -> None:
        """broker 不可用时把任务标为失败并保留原因，便于人工重试。"""
        message = f"任务入队失败：{type(exc).__name__}: {exc}"[:1000]
        await self.session.execute(
            update(Task)
            .where(Task.id == task_id)
            .values(status=TaskStatus.FAILED, last_error=message, finished_at=utcnow())
        )
        await self.session.commit()

    async def list_tasks(
        self,
        *,
        page: int,
        page_size: int,
        status: str | None = None,
        task_type: str | None = None,
        keyword: str | None = None,
        created_from=None,
        created_to=None,
    ) -> tuple[list[Task], int]:
        return await self.tasks.list(
            page=page,
            page_size=page_size,
            status=status,
            task_type=task_type,
            keyword=keyword,
            created_from=created_from,
            created_to=created_to,
        )

    async def get_task(self, task_id: int) -> Task:
        task = await self.tasks.get_by_id(task_id)
        if task is None:
            raise AppError(ErrorCode.NOT_FOUND, "任务不存在", status_code=404)
        return task

    async def retry_task(self, task_id: int) -> Task:
        """仅允许重试失败任务；分布式锁防止并发重复派发（Redis 不可用时降级无锁）。"""
        async with distributed_lock(f"task:retry:{task_id}", ttl_seconds=15) as acquired:
            if not acquired:
                raise AppError(ErrorCode.CONFLICT, "任务正在处理中，请稍后重试", status_code=409)
            return await self._retry_task_locked(task_id)

    async def _retry_task_locked(self, task_id: int) -> Task:
        task = await self.get_task(task_id)
        if task.status != TaskStatus.FAILED:
            raise AppError(ErrorCode.BAD_REQUEST, "只有失败的任务可以重试", status_code=400)

        task.status = TaskStatus.PENDING
        task.attempts = 0
        task.result = None
        task.last_error = None
        task.started_at = None
        task.finished_at = None
        await commit_or_conflict(self.session, "任务状态更新失败，请稍后重试")

        dispatched = await self.dispatch_task(task.id)
        if not dispatched:
            raise AppError(
                ErrorCode.SERVICE_UNAVAILABLE,
                "任务队列暂不可用，任务已保留，请稍后重试",
                status_code=503,
            )
        await self._refresh(task)
        return task

    async def _refresh(self, task: Task) -> None:
        stmt = select(Task).where(Task.id == task.id).execution_options(populate_existing=True)
        fresh = (await self.session.execute(stmt)).scalar_one_or_none()
        if fresh is not None:
            for column in Task.__table__.columns.keys():
                setattr(task, column, getattr(fresh, column))
