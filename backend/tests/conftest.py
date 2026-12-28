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
os.environ["CELERY_TASK_ALWAYS_EAGER"] = "true"
os.environ["EMAIL_BACKEND"] = "console"
os.environ["REDIS_URL"] = "redis://127.0.0.1:6379/15"
os.environ["CACHE_DOUBLE_DELETE_DELAY_SECONDS"] = "0"
os.environ["OPS_SECRET_KEY"] = "FAup1P0EMgSV8wiC3Yu3-0TW0ExRS5hoPARkDlSOodc="
get_settings.cache_clear()

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import delete, update  # noqa: E402

from app.core.permissions import PERMISSION_DEFINITIONS  # noqa: E402
from app.core.redis import get_redis, reset_redis  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.database_admin import ensure_database  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models.auth import Captcha, TokenBlacklist  # noqa: E402
from app.models.config import SystemConfig  # noqa: E402
from app.models.department import Department  # noqa: E402
from app.models.dict import DictItem, DictType  # noqa: E402
from app.models.file import FileRecord  # noqa: E402
from app.models.log import LoginLog, OperationLog  # noqa: E402
from app.models.menu import Menu  # noqa: E402
from app.models.notification import Notification  # noqa: E402
from app.models.ops import DeployRecord, OpsConfig  # noqa: E402
from app.models.permission import Permission  # noqa: E402
from app.models.role import Role, sys_role_permissions  # noqa: E402
from app.models.task import Task  # noqa: E402
from app.models.user import User, sys_user_roles  # noqa: E402


@pytest.fixture(autouse=True)
async def prepare_database():
    await ensure_database(_TEST_DATABASE_URL)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    reset_redis()
    redis_client = get_redis()
    if redis_client is not None:
        await redis_client.flushdb()

    async with SessionLocal() as session:
        await session.execute(delete(sys_user_roles))
        await session.execute(delete(sys_role_permissions))
        await session.execute(delete(FileRecord))
        await session.execute(delete(Notification))
        await session.execute(delete(Task))
        await session.execute(delete(OpsConfig))
        await session.execute(delete(DeployRecord))
        await session.execute(delete(OperationLog))
        await session.execute(delete(LoginLog))
        await session.execute(delete(TokenBlacklist))
        await session.execute(delete(Captcha))
        await session.execute(delete(DictItem))
        await session.execute(delete(DictType))
        await session.execute(delete(SystemConfig))
        await session.execute(update(Menu).values(parent_id=None))
        await session.execute(delete(Menu))
        await session.execute(delete(User))
        # 部门自关联外键为 RESTRICT，先解除父子关系再整表清理
        await session.execute(update(Department).values(parent_id=None))
        await session.execute(delete(Department))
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
        client = get_redis()
        if client is not None:
            try:
                await client.flushdb()
            except Exception:  # noqa: BLE001 - 测试清理不影响结果
                pass
        reset_redis()
        await engine.dispose()


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as http_client:
        yield http_client
