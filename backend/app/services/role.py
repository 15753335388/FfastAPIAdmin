"""角色与权限分配业务规则。

除常规唯一性与占用检查外，还保证：内置角色受保护；非超级管理员只能创建或
修改权限范围不超过自身的角色，防止借角色管理能力间接提权。
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, ErrorCode
from app.models.permission import Permission
from app.models.role import Role
from app.models.user import User
from app.repositories.permission import PermissionRepository
from app.repositories.role import RoleRepository
from app.schemas.role import RoleCreate, RoleUpdate
from app.services.common import commit_or_conflict, ensure_permissions_cover
from app.services.data_scope import SCOPE_PRIORITY, resolve_scope_name


class RoleService:
    """角色管理服务；写操作在全部校验通过后统一提交事务。"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.roles = RoleRepository(session)
        self.permissions = PermissionRepository(session)

    async def list_roles(
        self, *, page: int, page_size: int, keyword: str | None = None
    ) -> tuple[list[Role], int]:
        """分页返回角色及各自权限。"""
        return await self.roles.list(page=page, page_size=page_size, keyword=keyword)

    async def get_role(self, role_id: int) -> Role:
        """按 ID 读取角色（含权限），不存在时抛出 404。"""
        role = await self.roles.get_by_id(role_id)
        if role is None:
            raise AppError(ErrorCode.NOT_FOUND, "角色不存在", status_code=404)
        return role

    async def _get_permissions(self, permission_ids: list[int]) -> list[Permission]:
        """按 ID 加载权限并校验无缺失，避免绑定不存在的权限。"""
        permissions = await self.permissions.get_by_ids(permission_ids)
        if len(permissions) != len(permission_ids):
            raise AppError(ErrorCode.BAD_REQUEST, "部分权限不存在", status_code=400)
        return permissions

    @staticmethod
    def _ensure_data_scope_cover(actor: User, target_scope: str) -> None:
        """非超管不能创建或修改出比自身更宽的数据权限范围。"""
        if actor.is_superuser:
            return
        actor_scope = resolve_scope_name(actor)
        if SCOPE_PRIORITY.get(target_scope, 0) > SCOPE_PRIORITY.get(actor_scope, 0):
            raise AppError(
                ErrorCode.FORBIDDEN,
                "不能设置超出自身的数据权限范围",
                status_code=403,
            )

    @staticmethod
    def _codes(permissions: list[Permission]) -> set[str]:
        return {permission.code for permission in permissions}

    async def create_role(self, payload: RoleCreate, actor: User) -> Role:
        """创建自定义角色并授予权限；非超级管理员只能授出自己拥有的权限。"""
        if await self.roles.name_exists(payload.name):
            raise AppError(ErrorCode.CONFLICT, "角色名称已存在", status_code=409)
        if await self.roles.code_exists(payload.code):
            raise AppError(ErrorCode.CONFLICT, "角色编码已存在", status_code=409)

        permissions = await self._get_permissions(payload.permission_ids)
        ensure_permissions_cover(actor, self._codes(permissions), "分配这些权限")
        self._ensure_data_scope_cover(actor, payload.data_scope)

        role = Role(
            name=payload.name,
            code=payload.code,
            description=payload.description,
            is_builtin=False,
            data_scope=payload.data_scope,
        )
        role.permissions = permissions
        await self.roles.add(role)
        await commit_or_conflict(self.session, "角色名称或编码已存在")
        return await self.get_role(role.id)

    async def update_role(self, role_id: int, payload: RoleUpdate, actor: User) -> Role:
        """局部更新角色；内置角色仅超级管理员可改且编码固定，权限变更同样做越权检查。"""
        role = await self.get_role(role_id)

        if role.is_builtin and not actor.is_superuser:
            raise AppError(ErrorCode.FORBIDDEN, "只有超级管理员可以修改内置角色", status_code=403)
        ensure_permissions_cover(actor, self._codes(role.permissions), "管理该角色")

        data = payload.model_dump(exclude_unset=True)
        permission_ids = data.pop("permission_ids", None)

        if role.is_builtin and data.get("data_scope") not in (None, "all"):
            raise AppError(ErrorCode.BAD_REQUEST, "内置角色数据权限必须为全部数据", status_code=400)
        if "data_scope" in data:
            self._ensure_data_scope_cover(actor, data["data_scope"])

        name = data.get("name")
        if name is not None and name != role.name:
            if await self.roles.name_exists(name, exclude_id=role.id):
                raise AppError(ErrorCode.CONFLICT, "角色名称已存在", status_code=409)

        code = data.get("code")
        if code is not None and code != role.code:
            if role.is_builtin:
                raise AppError(ErrorCode.BAD_REQUEST, "内置角色编码不可修改", status_code=400)
            if await self.roles.code_exists(code, exclude_id=role.id):
                raise AppError(ErrorCode.CONFLICT, "角色编码已存在", status_code=409)

        permissions: list[Permission] | None = None
        if permission_ids is not None:
            permissions = await self._get_permissions(permission_ids)
            ensure_permissions_cover(actor, self._codes(permissions), "分配这些权限")

        for field, value in data.items():
            setattr(role, field, value)
        if permissions is not None:
            role.permissions = permissions

        await commit_or_conflict(self.session, "角色名称或编码已存在")
        return await self.get_role(role.id)

    async def delete_role(self, role_id: int, actor: User) -> None:
        """删除未被用户占用的自定义角色；内置角色始终不可删除。"""
        role = await self.get_role(role_id)
        if role.is_builtin:
            raise AppError(ErrorCode.CONFLICT, "内置角色不可删除", status_code=409)
        ensure_permissions_cover(actor, self._codes(role.permissions), "删除该角色")
        if await self.roles.count_users(role.id) > 0:
            raise AppError(
                ErrorCode.CONFLICT,
                "角色已分配给用户，请先解除分配后再删除",
                status_code=409,
            )
        await self.roles.delete(role)
        await commit_or_conflict(self.session, "角色删除失败，请稍后重试")

    async def list_permissions(self) -> list[Permission]:
        """返回全部可分配权限项，供角色配置界面使用。"""
        return await self.permissions.list_all()
