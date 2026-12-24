"""API 总路由；版本前缀（/api/v1）由 main.create_app 统一挂载。"""

from fastapi import APIRouter

from app.api.v1 import router as v1_router

api_router = APIRouter()
api_router.include_router(v1_router)
