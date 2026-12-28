"""健康检查路由：无需认证，真实执行一次数据库查询而非只返回进程存活。"""

import logging

from fastapi import APIRouter, Request
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import DbSession
from app.api.responses import success
from app.core.exceptions import AppError, ErrorCode
from app.core.redis import ping_redis
from app.schemas.common import ApiResponse
from app.schemas.health import HealthOut

logger = logging.getLogger(__name__)
router = APIRouter(tags=["系统"])


@router.get("/health", response_model=ApiResponse[HealthOut], summary="健康检查")
async def health_check(request: Request, db: DbSession) -> ApiResponse[HealthOut]:
    """数据库可用返回 200；连接/查询失败转换为 503，不向探活方泄露底层错误。"""
    try:
        await db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        logger.exception("健康检查：数据库不可用")
        raise AppError(
            ErrorCode.SERVICE_UNAVAILABLE,
            "数据库暂不可用",
            status_code=503,
        ) from exc
    redis_status = await ping_redis()
    return success(HealthOut(status="ok", database="ok", redis=redis_status), request)
