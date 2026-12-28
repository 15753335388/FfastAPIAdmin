"""认证路由：登录、验证码、刷新令牌、退出登录、修改密码与查询当前用户。"""

from fastapi import APIRouter, Request

from app.api.deps import (
    AccessTokenPayload,
    AuthServiceDep,
    CaptchaServiceDep,
    CurrentUser,
)
from app.api.responses import success
from app.schemas.auth import (
    CaptchaOut,
    ChangePasswordRequest,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    TokenResponse,
)
from app.schemas.common import ApiResponse
from app.schemas.user import UserOut

router = APIRouter(prefix="/auth", tags=["认证"])


@router.post("/login", response_model=ApiResponse[TokenResponse], summary="账号密码登录")
async def login(
    request: Request,
    payload: LoginRequest,
    service: AuthServiceDep,
) -> ApiResponse[TokenResponse]:
    tokens = await service.login(
        payload.username,
        payload.password,
        captcha_id=payload.captcha_id,
        captcha_code=payload.captcha_code,
    )
    return success(tokens, request)


@router.get("/captcha", response_model=ApiResponse[CaptchaOut], summary="获取图形验证码")
async def get_captcha(
    request: Request,
    service: CaptchaServiceDep,
) -> ApiResponse[CaptchaOut]:
    return success(await service.create(), request)


@router.post("/refresh", response_model=ApiResponse[TokenResponse], summary="刷新令牌")
async def refresh(
    request: Request,
    payload: RefreshRequest,
    service: AuthServiceDep,
) -> ApiResponse[TokenResponse]:
    return success(await service.refresh(payload.refresh_token), request)


@router.post("/logout", response_model=ApiResponse[None], summary="退出登录")
async def logout(
    request: Request,
    token_payload: AccessTokenPayload,
    current_user: CurrentUser,
    service: AuthServiceDep,
    payload: LogoutRequest | None = None,
) -> ApiResponse[None]:
    refresh_token = payload.refresh_token if payload else None
    await service.logout(current_user, token_payload, refresh_token)
    return success(None, request, message="已退出登录")


@router.post(
    "/change-password",
    response_model=ApiResponse[TokenResponse],
    summary="修改当前用户密码",
)
async def change_password(
    request: Request,
    payload: ChangePasswordRequest,
    current_user: CurrentUser,
    service: AuthServiceDep,
) -> ApiResponse[TokenResponse]:
    tokens = await service.change_password(current_user, payload)
    return success(tokens, request, message="密码已修改")


@router.get("/me", response_model=ApiResponse[UserOut], summary="当前登录用户")
async def read_current_user(
    request: Request,
    current_user: CurrentUser,
) -> ApiResponse[UserOut]:
    return success(UserOut.model_validate(current_user), request)
