"""v1 路由聚合：新增业务模块时在此注册对应 router。"""

from fastapi import APIRouter

from app.api.v1 import auth, health, permissions, roles, users

router = APIRouter()
router.include_router(health.router)
router.include_router(auth.router)
router.include_router(users.router)
router.include_router(roles.router)
router.include_router(permissions.router)
