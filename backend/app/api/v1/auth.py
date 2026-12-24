"""认证路由：登录、刷新令牌和查询当前用户；路由层只绑定参数并调用 AuthService。"""

from fastapi import APIRouter, Request

from app.api.deps import AuthServiceDep, CurrentUser
from app.api.responses import success
from app.schemas.auth import LoginRequest, RefreshRequest, TokenResponse
from app.schemas.common import ApiResponse
from app.schemas.user import UserOut

router = APIRouter(prefix="/auth", tags=["认证"])


@router.post("/login", response_model=ApiResponse[TokenResponse], summary="账号密码登录")
async def login(
    request: Request,
    payload: LoginRequest,
    service: AuthServiceDep,
) -> ApiResponse[TokenResponse]:
    return success(await service.login(payload.username, payload.password), request)


@router.post("/refresh", response_model=ApiResponse[TokenResponse], summary="刷新令牌")
async def refresh(
    request: Request,
    payload: RefreshRequest,
    service: AuthServiceDep,
) -> ApiResponse[TokenResponse]:
    return success(await service.refresh(payload.refresh_token), request)


@router.get("/me", response_model=ApiResponse[UserOut], summary="当前登录用户")
async def read_current_user(
    request: Request,
    current_user: CurrentUser,
) -> ApiResponse[UserOut]:
    return success(UserOut.model_validate(current_user), request)
