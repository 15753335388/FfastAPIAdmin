"""Celery 应用配置。

broker 使用 RabbitMQ（amqp），任务状态以 MySQL `sys_task` 为准；worker 启动命令：
`celery -A app.worker.celery_app:celery_app worker --loglevel=INFO`。
"""

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "fastapi_admin",
    broker=settings.celery_broker_url_value,
    include=["app.worker.tasks"],
)

celery_app.conf.update(
    task_default_queue="fastapi_admin",
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_always_eager=settings.celery_task_always_eager,
    task_eager_propagates=False,
    # 任务先落库再入队，acks_late + 手动重试可避免 worker 崩溃时消息丢失
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_reject_on_worker_lost=True,
    task_soft_time_limit=max(1, settings.celery_task_time_limit - 10),
    task_time_limit=settings.celery_task_time_limit,
    broker_connection_retry_on_startup=True,
)
