"""建库辅助：供 scripts/create_database.py 和测试初始化复用。

数据库名无法作为 SQL 绑定参数传入，因此先严格校验标识符字符集，再拼接 DDL。
"""

import re

import aiomysql
from sqlalchemy.engine import make_url

_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9_]+$")


async def ensure_database(database_url: str) -> str:
    """按 URL 中的库名检查并按需创建 utf8mb4 数据库，返回库名。

    只连接 MySQL 实例而不选择库，因此目标库尚不存在时也可执行；不负责建表。
    """
    url = make_url(database_url)
    database = url.database
    if not database or not _IDENTIFIER_RE.fullmatch(database):
        raise ValueError("数据库名只能包含字母、数字和下划线")

    conn = await aiomysql.connect(
        host=url.host or "127.0.0.1",
        port=url.port or 3306,
        user=url.username,
        password=url.password or "",
        charset="utf8mb4",
        autocommit=True,
    )
    try:
        async with conn.cursor() as cursor:
            await cursor.execute(
                "SELECT 1 FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = %s",
                (database,),
            )
            # 先查询再建库，避免 CREATE DATABASE IF NOT EXISTS 在库已存在时产生告警
            if await cursor.fetchone() is None:
                await cursor.execute(
                    f"CREATE DATABASE `{database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"
                )
    finally:
        conn.close()
    return database
