"""用户管理业务规则。

职责：校验操作者是否有权管理目标账号、阻止越权授权与误操作（停用/删除自己、
移除最后一个超级管理员），并在所有校验通过后提交事务。
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, ErrorCode
from app.core.security import hash_password
from app.models.department import Department
from app.models.role import Role
from app.models.user import User
from app.repositories.department import DepartmentRepository
from app.repositories.role import RoleRepository
from app.repositories.user import UserRepository
from app.schemas.user import UserCreate, UserResetPassword, UserUpdate
from app.services.common import commit_or_conflict, ensure_permissions_cover
from app.services.data_scope import allowed_dept_ids, build_user_scope_filter, can_access_user
from app.utils.time import utcnow


class UserService:
    """用户管理服务；每个写方法自行提交事务，失败时由统一 helper 回滚。"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)
        self.roles = RoleRepository(session)
        self.departments = DepartmentRepository(session)

    async def list_users(
        self,
        *,
        actor: User,
        page: int,
        page_size: int,
        keyword: str | None = None,
        is_active: bool | None = None,
    ) -> tuple[list[User], int]:
        """返回当前数据权限范围内的分页用户列表与总数；功能权限由路由依赖完成。"""
        scope_filter = await build_user_scope_filter(actor, self.departments)
        return await self.users.list(
            page=page,
            page_size=page_size,
            keyword=keyword,
            is_active=is_active,
            scope_filter=scope_filter,
        )

    async def get_user(self, user_id: int) -> User:
        """按 ID 获取用户，不存在时统一抛出 404 业务异常。"""
        user = await self.users.get_by_id(user_id)
        if user is None:
            raise AppError(ErrorCode.NOT_FOUND, "用户不存在", status_code=404)
        return user

    async def get_user_for_actor(self, user_id: int, actor: User) -> User:
        """读取用户并校验目标位于操作者数据权限范围内。"""
        target = await self.get_user(user_id)
        await self._ensure_user_in_scope(actor, target)
        return target

    async def _ensure_user_in_scope(self, actor: User, target: User) -> None:
        """目标用户不在操作者数据范围内时返回 403。"""
        scope_filter = await build_user_scope_filter(actor, self.departments)
        if not can_access_user(scope_filter, target):
            raise AppError(ErrorCode.FORBIDDEN, "无权操作该用户", status_code=403)

    async def _resolve_department(self, dept_id: int | None) -> Department | None:
        if dept_id is None:
            return None
        department = await self.departments.get_by_id(dept_id)
        if department is None:
            raise AppError(ErrorCode.BAD_REQUEST, "部门不存在", status_code=400)
        return department

    async def _ensure_dept_in_scope(self, actor: User, dept_id: int | None) -> None:
        """非全部数据权限的账号只能把用户分配到自身范围覆盖的部门。"""
        scope_filter = await build_user_scope_filter(actor, self.departments)
        allowed = allowed_dept_ids(scope_filter)
        if allowed is None:
            return
        if dept_id is None or dept_id not in allowed:
            raise AppError(
                ErrorCode.FORBIDDEN,
                "当前数据权限不允许操作该部门",
                status_code=403,
            )

    async def _resolve_roles(self, role_ids: list[int], actor: User) -> list[Role]:
        """校验角色存在，并确保操作者拥有这些角色包含的全部权限。

        这是防提权的关键：仅有 user:update 的账号不能把高权限角色绑给任何人。
        """
        roles = await self.roles.get_by_ids(role_ids)
        if len(roles) != len(role_ids):
            raise AppError(ErrorCode.BAD_REQUEST, "部分角色不存在", status_code=400)
        required_codes = {permission.code for role in roles for permission in role.permissions}
        ensure_permissions_cover(actor, required_codes, "分配这些角色")
        return roles

    async def _ensure_can_manage_superuser(self, actor: User, target: User) -> None:
        """普通管理员即使拥有用户编辑权限，也不能改动超级管理员账号。"""
        if target.is_superuser and not actor.is_superuser:
            raise AppError(
                ErrorCode.FORBIDDEN,
                "只有超级管理员可以操作超级管理员账号",
                status_code=403,
            )

    async def _ensure_superuser_remains(
        self, target: User, *, new_is_active: bool, new_is_superuser: bool
    ) -> None:
        """停用、降权或删除最后一个可用超级管理员前进行拦截。"""
        if not (target.is_superuser and target.is_active):
            return
        if new_is_active and new_is_superuser:
            return
        others = await self.users.count_active_superusers(exclude_id=target.id)
        if others == 0:
            raise AppError(
                ErrorCode.CONFLICT,
                "系统至少需要保留一个启用状态的超级管理员",
                status_code=409,
            )

    async def create_user(self, payload: UserCreate, actor: User) -> User:
        """创建用户并绑定角色；先做业务校验，最后一次性提交，任何失败都不会落库。"""
        if payload.is_superuser and not actor.is_superuser:
            raise AppError(
                ErrorCode.FORBIDDEN,
                "只有超级管理员可以创建超级管理员账号",
                status_code=403,
            )
        if await self.users.username_exists(payload.username):
            raise AppError(ErrorCode.CONFLICT, "用户名已存在", status_code=409)
        if payload.email and await self.users.email_exists(str(payload.email)):
            raise AppError(ErrorCode.CONFLICT, "邮箱已被使用", status_code=409)

        roles = await self._resolve_roles(payload.role_ids, actor)
        department = await self._resolve_department(payload.dept_id)
        await self._ensure_dept_in_scope(actor, payload.dept_id)
        user = User(
            username=payload.username,
            hashed_password=hash_password(payload.password),
            nickname=payload.nickname,
            email=str(payload.email) if payload.email else None,
            dept_id=department.id if department else None,
            is_active=payload.is_active,
            is_superuser=payload.is_superuser,
            # 管理员创建的初始密码首次登录必须修改
            must_change_password=True,
            password_changed_at=utcnow(),
        )
        user.roles = roles
        await self.users.add(user)
        await commit_or_conflict(self.session, "用户名或邮箱已存在")
        return await self.get_user(user.id)

    async def update_user(self, user_id: int, payload: UserUpdate, actor: User) -> User:
        """局部更新用户。

        exclude_unset 保证未提交的字段不被覆盖；nickname/email 显式传 null 表示清空，
        而其他可空 schema 字段已在 Pydantic 层拒绝显式 null。
        """
        target = await self.get_user(user_id)
        await self._ensure_user_in_scope(actor, target)
        await self._ensure_can_manage_superuser(actor, target)

        data = payload.model_dump(exclude_unset=True)
        role_ids = data.pop("role_ids", None)

        if "dept_id" in data:
            department = await self._resolve_department(data["dept_id"])
            await self._ensure_dept_in_scope(actor, data["dept_id"])
            data["dept_id"] = department.id if department else None

        # 防止管理员把自己锁在系统外，或普通管理员通过改自己的角色提权
        if actor.id == target.id and data.get("is_active") is False:
            raise AppError(ErrorCode.BAD_REQUEST, "不能停用当前登录账号", status_code=400)
        if actor.id == target.id and role_ids is not None and not actor.is_superuser:
            raise AppError(ErrorCode.FORBIDDEN, "不能修改自己的角色", status_code=403)

        if data.get("is_superuser") is True and not actor.is_superuser:
            raise AppError(
                ErrorCode.FORBIDDEN,
                "只有超级管理员可以授予超级管理员身份",
                status_code=403,
            )

        new_is_active = data.get("is_active", target.is_active)
        new_is_superuser = data.get("is_superuser", target.is_superuser)
        await self._ensure_superuser_remains(
            target, new_is_active=new_is_active, new_is_superuser=new_is_superuser
        )

        username = data.get("username")
        if username is not None and username != target.username:
            if await self.users.username_exists(username, exclude_id=target.id):
                raise AppError(ErrorCode.CONFLICT, "用户名已存在", status_code=409)

        if "email" in data:
            email = data["email"]
            if email is not None:
                email = str(email)
                if email != target.email and await self.users.email_exists(
                    email, exclude_id=target.id
                ):
                    raise AppError(ErrorCode.CONFLICT, "邮箱已被使用", status_code=409)
            data["email"] = email

        roles: list[Role] | None = None
        if role_ids is not None:
            roles = await self._resolve_roles(role_ids, actor)

        for field, value in data.items():
            setattr(target, field, value)
        if roles is not None:
            target.roles = roles

        await commit_or_conflict(self.session, "用户名或邮箱已存在")
        return await self.get_user(target.id)

    async def reset_password(self, user_id: int, payload: UserResetPassword, actor: User) -> None:
        """管理员重置密码：要求下次登录改密，并使该用户已签发令牌立即失效。"""
        target = await self.get_user(user_id)
        await self._ensure_user_in_scope(actor, target)
        await self._ensure_can_manage_superuser(actor, target)
        target.hashed_password = hash_password(payload.new_password)
        target.password_changed_at = utcnow()
        target.must_change_password = True
        target.token_version += 1
        target.failed_login_attempts = 0
        target.locked_until = None
        await commit_or_conflict(self.session, "密码重置失败，请稍后重试")

    async def force_logout(self, user_id: int, actor: User) -> None:
        """强制下线：递增令牌版本，使目标用户所有已签发令牌立即失效。"""
        target = await self.get_user(user_id)
        await self._ensure_user_in_scope(actor, target)
        await self._ensure_can_manage_superuser(actor, target)
        target.token_version += 1
        await commit_or_conflict(self.session, "强制下线失败，请稍后重试")

    async def delete_user(self, user_id: int, actor: User) -> None:
        """删除用户；禁止删除自己、超级管理员（由普通管理员操作）及最后一个可用超管。"""
        target = await self.get_user(user_id)
        if target.id == actor.id:
            raise AppError(ErrorCode.BAD_REQUEST, "不能删除当前登录账号", status_code=400)
        await self._ensure_user_in_scope(actor, target)
        await self._ensure_can_manage_superuser(actor, target)
        await self._ensure_superuser_remains(target, new_is_active=False, new_is_superuser=False)
        await self.users.delete(target)
        await commit_or_conflict(self.session, "用户删除失败，请稍后重试")
