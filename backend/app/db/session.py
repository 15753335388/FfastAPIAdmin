"""SQLAlchemy 异步引擎与会话工厂。

engine 为进程级单例，由应用 lifespan 在退出时统一释放；每个请求通过依赖
获取独立 AsyncSession。
"""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

settings = get_settings()

if settings.app_env == "test":
    # 测试中每个用例使用独立事件循环，NullPool 避免连接跨循环复用
    engine = create_async_engine(
        settings.database_url_value,
        echo=False,
        poolclass=NullPool,
    )
else:
    engine = create_async_engine(
        settings.database_url_value,
        echo=False,
        pool_pre_ping=True,
        pool_recycle=settings.db_pool_recycle,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
    )

SessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    # 提交后仍可读取已加载的属性/关系，接口返回前无需重新查询（仓库中会显式刷新）
    expire_on_commit=False,
    # 由 service 控制 flush/commit 时机，避免查询前意外写出半成品数据
    autoflush=False,
)
