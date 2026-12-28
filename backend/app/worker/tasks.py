"""Celery 任务入口：按任务 ID 执行 `sys_task` 中的一条任务。

Celery worker 是同步进程，每次执行通过独立事件循环、独立异步 engine（NullPool）
调用任务执行器，避免连接池跨事件循环复用；重试由数据库 attempts/max_attempts 控制，
通过 Celery 的 countdown 延迟重新入队。
"""

import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.services.task_runner import run_task_attempt
from app.worker.celery_app import celery_app


async def _run_once(task_id: int) -> tuple[bool, int]:
    settings = get_settings()
    engine = create_async_engine(settings.database_url_value, poolclass=NullPool)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    try:
        return await run_task_attempt(task_id, session_factory)
    finally:
        await engine.dispose()


@celery_app.task(bind=True, name="app.worker.tasks.execute_task")
def execute_task(self, task_id: int) -> None:
    """执行任务的一次尝试；需要重试时抛出 Celery Retry 延迟重新入队。"""
    should_retry, delay = asyncio.run(_run_once(task_id))
    if should_retry:
        raise self.retry(countdown=delay, max_retries=None)
