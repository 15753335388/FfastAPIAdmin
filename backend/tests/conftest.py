"""测试固定使用独立的 *_test 数据库，并在每个用例前清空业务表。"""

import os

from app.core.config import Settings, get_settings

# 必须在导入应用模块（尤其是 app.db.session）之前把连接切到测试库
_base_settings = Settings()
_TEST_DATABASE_URL = _base_settings.test_database_url
os.environ["APP_ENV"] = "test"
os.environ["DEBUG"] = "false"
os.environ["LOG_LEVEL"] = "WARNING"
os.environ["DATABASE_URL"] = _TEST_DATABASE_URL
get_settings.cache_clear()

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import delete  # noqa: E402

from app.core.permissions import PERMISSION_DEFINITIONS  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.database_admin import ensure_database  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models.permission import Permission  # noqa: E402
from app.models.role import Role, sys_role_permissions  # noqa: E402
from app.models.user import User, sys_user_roles  # noqa: E402


@pytest.fixture(autouse=True)
async def prepare_database():
    await ensure_database(_TEST_DATABASE_URL)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async with SessionLocal() as session:
        await session.execute(delete(sys_user_roles))
        await session.execute(delete(sys_role_permissions))
        await session.execute(delete(User))
        await session.execute(delete(Role))
        await session.execute(delete(Permission))
        # 与正式环境种子保持一致的基础权限项
        session.add_all(
            Permission(code=item.code, name=item.name, description=item.description)
            for item in PERMISSION_DEFINITIONS
        )
        await session.commit()

    try:
        yield
    finally:
        await engine.dispose()


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as http_client:
        yield http_client
