"""应用入口：创建 FastAPI 实例并装配配置、日志、中间件、异常处理器与路由。

业务实现按 core / db / models / schemas / repositories / services / api 分层，
本文件只负责组装，不放置业务规则。
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.audit import OperationLogMiddleware
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.core.redis import close_redis
from app.db.session import engine

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """应用生命周期：启动时记录环境，退出时释放全局数据库连接池。"""
    settings = get_settings()
    logger.info("%s 已启动（环境：%s）", settings.app_name, settings.app_env)
    try:
        yield
    finally:
        await close_redis()
        await engine.dispose()
        logger.info("数据库连接池已关闭")


def create_app() -> FastAPI:
    """应用工厂；测试可多次调用生成独立实例，模块级 `app` 供 ASGI 服务器加载。"""
    settings = get_settings()
    # 配置日志要早于其他组件初始化，确保启动异常也按统一格式输出
    configure_logging(settings.log_level)

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        debug=settings.debug,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
            expose_headers=["X-Request-ID", "Content-Disposition"],
        )
    # 最后添加的中间件位于最外层：RequestContext 先写入 request_id/客户端信息，
    # 内层操作日志中间件才能拿到完整上下文
    app.add_middleware(OperationLogMiddleware)
    app.add_middleware(RequestContextMiddleware)

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.api_v1_prefix)

    @app.get("/", include_in_schema=False)
    async def root() -> dict[str, str]:
        return {
            "name": settings.app_name,
            "docs": "/docs",
            "health": f"{settings.api_v1_prefix}/health",
        }

    return app


app = create_app()
