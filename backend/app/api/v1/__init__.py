"""v1 路由聚合：新增业务模块时在此注册对应 router。"""

from fastapi import APIRouter

from app.api.v1 import (
    auth,
    configs,
    departments,
    dicts,
    emails,
    files,
    health,
    logs,
    menus,
    notifications,
    ops,
    permissions,
    roles,
    tasks,
    users,
)

router = APIRouter()
router.include_router(health.router)
router.include_router(auth.router)
router.include_router(users.router)
router.include_router(roles.router)
router.include_router(permissions.router)
router.include_router(files.router)
router.include_router(logs.router)
router.include_router(configs.router)
router.include_router(dicts.router)
router.include_router(departments.router)
router.include_router(menus.router)
router.include_router(notifications.router)
router.include_router(emails.router)
router.include_router(ops.router)
router.include_router(tasks.router)
