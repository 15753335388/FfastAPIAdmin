"""幂等创建开发库与测试库（utf8mb4）。"""

import asyncio
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.core.config import get_settings  # noqa: E402
from app.db.database_admin import ensure_database  # noqa: E402


async def main() -> None:
    """创建开发库和由它派生的测试库；只建库不建表，表结构交给 Alembic。"""
    settings = get_settings()
    development = await ensure_database(settings.database_url_value)
    testing = await ensure_database(settings.test_database_url)
    print(f"数据库已就绪：{development}（开发）、{testing}（测试）")


if __name__ == "__main__":
    asyncio.run(main())
