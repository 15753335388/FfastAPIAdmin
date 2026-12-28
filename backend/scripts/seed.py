"""幂等写入权限项、内置超级管理员角色和首个管理员账号。

管理员密码优先读取环境变量 SEED_ADMIN_PASSWORD；未配置时在交互终端输入。
已存在的管理员账号不会被重置密码或修改资料。
"""

import asyncio
import getpass
import re
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import selectinload  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.permissions import (  # noqa: E402
    PERMISSION_DEFINITIONS,
    SUPER_ADMIN_ROLE_CODE,
    SUPER_ADMIN_ROLE_NAME,
)
from app.core.security import hash_password  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.models.config import SystemConfig  # noqa: E402
from app.models.menu import Menu  # noqa: E402
from app.models.permission import Permission  # noqa: E402
from app.models.role import Role  # noqa: E402
from app.models.user import User  # noqa: E402
from app.utils.time import utcnow  # noqa: E402

_USERNAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{2,49}$")


async def ensure_permissions(session) -> list[Permission]:
    """按代码定义补齐/更新权限项，不删除代码中已移除的历史权限。"""
    existing = list((await session.execute(select(Permission))).scalars().all())
    by_code = {item.code: item for item in existing}

    for definition in PERMISSION_DEFINITIONS:
        permission = by_code.get(definition.code)
        if permission is None:
            permission = Permission(
                code=definition.code,
                name=definition.name,
                description=definition.description,
            )
            session.add(permission)
            by_code[definition.code] = permission
        else:
            permission.name = definition.name
            permission.description = definition.description

    await session.flush()
    return [by_code[definition.code] for definition in PERMISSION_DEFINITIONS]


_BUILTIN_CONFIGS = (
    {
        "key": "site.name",
        "name": "站点名称",
        "value": "FastAPI Admin",
        "value_type": "string",
        "group_name": "site",
        "description": "站点显示名称",
        "is_public": True,
    },
    {
        "key": "site.description",
        "name": "站点描述",
        "value": "基于 FastAPI 与 Vue 3 的管理后台",
        "value_type": "string",
        "group_name": "site",
        "description": "站点简介",
        "is_public": True,
    },
)


async def ensure_configs(session) -> int:
    """幂等写入内置配置；已存在的键不覆盖用户修改后的值。"""
    existing = set((await session.execute(select(SystemConfig.key))).scalars().all())
    created = 0
    for item in _BUILTIN_CONFIGS:
        if item["key"] in existing:
            continue
        session.add(SystemConfig(**item, is_builtin=True))
        created += 1
    await session.flush()
    return created


_BUILTIN_MENUS = (
    {
        "path": "/dashboard",
        "name": "工作台",
        "component": "dashboard/DashboardView",
        "icon": "DataBoard",
        "permission_code": None,
        "sort": 1,
    },
    {
        "path": "/users",
        "name": "用户管理",
        "component": "users/UsersView",
        "icon": "Monitor",
        "permission_code": "user:list",
        "sort": 2,
    },
    {
        "path": "/departments",
        "name": "组织架构",
        "component": "departments/DepartmentsView",
        "icon": "OfficeBuilding",
        "permission_code": "department:list",
        "sort": 3,
    },
    {
        "path": "/roles",
        "name": "角色管理",
        "component": "roles/RolesView",
        "icon": "UserFilled",
        "permission_code": "role:list",
        "sort": 4,
    },
    {
        "path": "/files",
        "name": "文件管理",
        "component": "files/FilesView",
        "icon": "FolderOpened",
        "permission_code": "file:list",
        "sort": 5,
    },
    {
        "path": "/logs",
        "name": "日志管理",
        "component": "logs/LogsView",
        "icon": "Document",
        "permission_code": "log:list",
        "sort": 6,
    },
    {
        "path": "/configs",
        "name": "系统配置",
        "component": "configs/ConfigsView",
        "icon": "Setting",
        "permission_code": "config:list",
        "sort": 7,
    },
    {
        "path": "/dicts",
        "name": "数据字典",
        "component": "dicts/DictsView",
        "icon": "Collection",
        "permission_code": "dict:list",
        "sort": 8,
    },
    {
        "path": "/menus",
        "name": "菜单管理",
        "component": "menus/MenusView",
        "icon": "Menu",
        "permission_code": "menu:list",
        "sort": 9,
    },
    {
        "path": "/profile",
        "name": "个人中心",
        "component": "profile/ProfileView",
        "icon": "Avatar",
        "permission_code": None,
        "sort": 10,
    },
    {
        "path": "/notifications",
        "name": "消息通知",
        "component": "notifications/NotificationsView",
        "icon": "Bell",
        "permission_code": None,
        "sort": 11,
    },
    {
        "path": "/tasks",
        "name": "任务管理",
        "component": "tasks/TasksView",
        "icon": "Tickets",
        "permission_code": "task:list",
        "sort": 12,
    },
    {
        "path": "/ops",
        "name": "运维发布",
        "component": "ops/OpsView",
        "icon": "Monitor",
        "permission_code": "ops:read",
        "sort": 13,
    },
)


async def ensure_menus(session) -> int:
    """幂等写入内置菜单；已存在的路径不覆盖用户修改后的配置。"""
    existing = set((await session.execute(select(Menu.path))).scalars().all())
    created = 0
    for item in _BUILTIN_MENUS:
        if item["path"] in existing:
            continue
        session.add(
            Menu(
                **item,
                type="menu",
                is_enabled=True,
                is_visible=True,
                is_builtin=True,
                description=None,
            )
        )
        created += 1
    await session.flush()
    return created


async def ensure_super_admin_role(session, permissions: list[Permission]) -> Role:
    """确保内置超级管理员角色存在并覆盖全部当前权限，重复执行结果一致。"""
    statement = (
        select(Role)
        .where(Role.code == SUPER_ADMIN_ROLE_CODE)
        .options(selectinload(Role.permissions))
    )
    role = (await session.execute(statement)).scalar_one_or_none()
    if role is None:
        role = Role(
            name=SUPER_ADMIN_ROLE_NAME,
            code=SUPER_ADMIN_ROLE_CODE,
            description="内置超级管理员角色，默认拥有全部权限",
            is_builtin=True,
        )
        session.add(role)
    role.is_builtin = True
    role.data_scope = "all"
    role.permissions = permissions
    await session.flush()
    return role


def resolve_admin_password() -> str:
    """优先读取环境变量；非交互环境必须显式提供，禁止内置默认密码。"""
    settings = get_settings()
    configured = settings.seed_admin_password
    if configured is not None:
        password = configured.get_secret_value()
        if len(password) < 8 or len(password) > 128:
            raise SystemExit("SEED_ADMIN_PASSWORD 长度必须在 8 到 128 位之间")
        return password

    if not sys.stdin.isatty():
        raise SystemExit("当前不是交互终端，请通过环境变量 SEED_ADMIN_PASSWORD 提供管理员密码")

    password = getpass.getpass("请输入超级管理员初始密码（至少 8 位）: ")
    confirmation = getpass.getpass("请再次输入密码: ")
    if password != confirmation:
        raise SystemExit("两次输入的密码不一致")
    if len(password) < 8 or len(password) > 128:
        raise SystemExit("密码长度必须在 8 到 128 位之间")
    return password


async def seed() -> None:
    """在单个事务内完成初始化；管理员已存在时不修改其密码和资料。"""
    settings = get_settings()
    username = settings.seed_admin_username
    if not _USERNAME_RE.fullmatch(username):
        raise SystemExit("SEED_ADMIN_USERNAME 不符合用户名规则")

    async with SessionLocal() as session:
        permissions = await ensure_permissions(session)
        role = await ensure_super_admin_role(session, permissions)
        await ensure_configs(session)
        await ensure_menus(session)

        statement = select(User).where(User.username == username).options(selectinload(User.roles))
        user = (await session.execute(statement)).scalar_one_or_none()
        created_admin = False
        if user is None:
            password = resolve_admin_password()
            user = User(
                username=username,
                hashed_password=hash_password(password),
                nickname="系统管理员",
                is_active=True,
                is_superuser=True,
                must_change_password=True,
                password_changed_at=utcnow(),
            )
            user.roles = [role]
            session.add(user)
            created_admin = True

        await session.commit()

    print(f"权限项已就绪：{len(permissions)} 项")
    print(f"内置角色已就绪：{role.name}（{role.code}）")
    if created_admin:
        print(f"已创建超级管理员：{username}")
    else:
        print(f"超级管理员已存在，未修改：{username}")


async def main() -> None:
    """脚本入口：无论成功与否都释放脚本进程创建的数据库连接池。"""
    try:
        await seed()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
