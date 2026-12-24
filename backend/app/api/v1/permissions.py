"""权限查询路由；权限项只读，由种子脚本维护。"""

from fastapi import APIRouter, Depends, Request

from app.api.deps import RoleServiceDep, require_permissions
from app.api.responses import success
from app.core.permissions import Perm
from app.schemas.common import ApiResponse
from app.schemas.permission import PermissionOut

router = APIRouter(prefix="/permissions", tags=["权限管理"])


@router.get("", response_model=ApiResponse[list[PermissionOut]], summary="权限列表")
async def list_permissions(
    request: Request,
    service: RoleServiceDep,
    _: None = Depends(require_permissions(Perm.PERMISSION_LIST)),
) -> ApiResponse[list[PermissionOut]]:
    permissions = await service.list_permissions()
    data = [PermissionOut.model_validate(item) for item in permissions]
    return success(data, request)
