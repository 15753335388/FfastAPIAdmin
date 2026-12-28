"""任务执行核心：单次尝试的状态流转、处理器调用、失败重试判断与退避计算。

被两处复用：
- Celery worker 的 `execute_task`（每次创建独立 engine 后调用）；
- `CELERY_TASK_ALWAYS_EAGER=true` 时 TaskService 在当前事件循环内直接调用。
"""

import json
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.models.task import Task, TaskStatus
from app.services.task_handlers import TASK_HANDLERS
from app.utils.time import utcnow

logger = logging.getLogger(__name__)

_MAX_ERROR_LENGTH = 1000
_MAX_RESULT_LENGTH = 2000
_MAX_RETRY_DELAY = 300


def retry_delay_seconds(attempts: int) -> int:
    """指数退避：base * 2^(attempts-1)，上限 300 秒。"""
    base = get_settings().celery_task_retry_base_seconds
    return min(base * (2 ** max(0, attempts - 1)), _MAX_RETRY_DELAY)


async def _load_task(
    session: AsyncSession, task_id: int, *, for_update: bool = False
) -> Task | None:
    stmt = select(Task).where(Task.id == task_id).execution_options(populate_existing=True)
    if for_update:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def run_task_attempt(
    task_id: int,
    session_factory: async_sessionmaker[AsyncSession],
) -> tuple[bool, int]:
    """执行一次任务尝试，返回 (是否需要重试, 重试延迟秒数)。

    仅 `pending` 状态的任务会被执行，其余状态直接跳过，避免重复消费。
    """
    async with session_factory() as session:
        task = await _load_task(session, task_id, for_update=True)
        if task is None or task.status != TaskStatus.PENDING:
            return False, 0

        task.status = TaskStatus.RUNNING
        task.started_at = utcnow()
        task.finished_at = None
        task.attempts += 1
        await session.commit()
        current_attempts = task.attempts
        task_type = task.task_type
        max_attempts = task.max_attempts

        handler = TASK_HANDLERS.get(task_type)
        try:
            if handler is None:
                raise RuntimeError(f"未注册的任务类型：{task_type}")
            payload: Any = json.loads(task.payload or "{}")
            if not isinstance(payload, dict):
                payload = {}
            result = await handler(session, payload)
        except Exception as exc:
            # handler 可能已改动会话内数据，整体回滚后再更新任务状态
            await session.rollback()
            task = await _load_task(session, task_id)
            if task is None:
                return False, 0
            task.last_error = f"{type(exc).__name__}: {exc}"[:_MAX_ERROR_LENGTH]
            if current_attempts < max_attempts:
                task.status = TaskStatus.PENDING
                await session.commit()
                delay = retry_delay_seconds(current_attempts)
                logger.warning(
                    "任务 %s 第 %s 次执行失败，%s 秒后重试：%s",
                    task_id,
                    current_attempts,
                    delay,
                    task.last_error,
                )
                return True, delay
            task.status = TaskStatus.FAILED
            task.finished_at = utcnow()
            await session.commit()
            logger.warning("任务 %s 重试耗尽，最终失败：%s", task_id, task.last_error)
            return False, 0

        task.status = TaskStatus.SUCCESS
        task.result = (str(result) if result is not None else "")[:_MAX_RESULT_LENGTH]
        task.last_error = None
        task.finished_at = utcnow()
        await session.commit()
        logger.info("任务 %s（%s）执行成功", task_id, task_type)
        return False, 0
