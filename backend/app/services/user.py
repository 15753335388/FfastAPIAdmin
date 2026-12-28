"""用户管理业务规则。

职责：校验操作者是否有权管理目标账号、阻止越权授权与误操作（停用/删除自己、
移除最后一个超级管理员），并在所有校验通过后提交事务；同时负责用户 Excel 导出、
模板生成与批量导入（全有或全无）。
"""

import asyncio
import re

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError, ErrorCode
from app.core.security import hash_password
from app.models.department import Department
from app.models.role import Role
from app.models.user import User
from app.repositories.department import DepartmentRepository
from app.repositories.role import RoleRepository
from app.repositories.user import UserRepository
from app.schemas.user import (
    UserCreate,
    UserImportError,
    UserImportResult,
    UserResetPassword,
    UserUpdate,
)
from app.services.common import commit_or_conflict, ensure_permissions_cover
from app.services.data_scope import allowed_dept_ids, build_user_scope_filter, can_access_user
from app.utils.excel import ExcelFormatError, ExcelLimitError, SheetSpec, read_rows
from app.utils.excel import build_workbook as build_excel_workbook
from app.utils.time import utcnow

# 导出列顺序与表头；列名同时用于导入模板，保证导出文件可回填后再导入
IMPORT_USERNAME = "用户名"
IMPORT_PASSWORD = "初始密码"
IMPORT_NICKNAME = "昵称"
IMPORT_EMAIL = "邮箱"
IMPORT_DEPT_CODE = "部门编码"
IMPORT_ROLE_CODES = "角色编码"
_IMPORT_COLUMNS = (
    IMPORT_USERNAME,
    IMPORT_PASSWORD,
    IMPORT_NICKNAME,
    IMPORT_EMAIL,
    IMPORT_DEPT_CODE,
    IMPORT_ROLE_CODES,
)
_REQUIRED_IMPORT_COLUMNS = (IMPORT_USERNAME, IMPORT_PASSWORD)
_FIELD_LABELS = {
    "username": IMPORT_USERNAME,
    "password": IMPORT_PASSWORD,
    "nickname": IMPORT_NICKNAME,
    "email": IMPORT_EMAIL,
}
_ROLE_CODE_SEPARATOR = re.compile(r"[,，]")
# 并发哈希初始密码的并发度：Argon2 内存开销较大，限制同时进行的哈希数量
_HASH_CONCURRENCY = 4


def _cell_text(value: object) -> str:
    """单元格值统一转为去空白文本；Excel 数字单元格可能带 .0 需还原为整数文本。"""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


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
        roles, department = await self._validate_new_user(payload, actor)
        user = self._new_user_entity(payload, roles, department)
        await self.users.add(user)
        await commit_or_conflict(self.session, "用户名或邮箱已存在")
        return await self.get_user(user.id)

    async def _validate_new_user(
        self, payload: UserCreate, actor: User
    ) -> tuple[list[Role], Department | None]:
        """单条创建的全部业务校验，返回已加载权限的角色与部门实体。"""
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
        return roles, department

    def _new_user_entity(
        self,
        payload: UserCreate,
        roles: list[Role],
        department: Department | None,
        *,
        hashed_password: str | None = None,
    ) -> User:
        """构造新用户实体（未加入会话）；导入场景可预计算哈希避免重复耗时。"""
        user = User(
            username=payload.username,
            hashed_password=hashed_password or hash_password(payload.password),
            nickname=payload.nickname,
            email=str(payload.email) if payload.email else None,
            dept_id=department.id if department else None,
            is_active=payload.is_active,
            is_superuser=payload.is_superuser,
            # 管理员创建与导入的初始密码首次登录必须修改
            must_change_password=True,
            password_changed_at=utcnow(),
        )
        user.roles = roles
        return user

    async def export_users(
        self,
        *,
        actor: User,
        keyword: str | None = None,
        is_active: bool | None = None,
    ) -> bytes:
        """按操作者数据范围与筛选条件导出用户为 xlsx 字节；超过上限返回 400。"""
        limit = get_settings().export_max_rows
        scope_filter = await build_user_scope_filter(actor, self.departments)
        users = await self.users.list_for_export(
            keyword=keyword,
            is_active=is_active,
            scope_filter=scope_filter,
            limit=limit + 1,
        )
        if len(users) > limit:
            raise AppError(
                ErrorCode.BAD_REQUEST,
                f"导出数据超过 {limit} 行上限，请缩小筛选范围",
                status_code=400,
            )

        headers = (
            "用户名",
            "昵称",
            "邮箱",
            "部门编码",
            "部门名称",
            "角色编码",
            "角色名称",
            "状态",
            "是否超管",
            "创建时间",
        )
        rows = [
            (
                user.username,
                user.nickname or "",
                user.email or "",
                user.department.code if user.department else "",
                user.department.name if user.department else "",
                ",".join(role.code for role in user.roles),
                ",".join(role.name for role in user.roles),
                "启用" if user.is_active else "停用",
                "是" if user.is_superuser else "否",
                user.created_at.strftime("%Y-%m-%d %H:%M:%S") if user.created_at else "",
            )
            for user in users
        ]
        return build_excel_workbook([SheetSpec(title="用户数据", headers=headers, rows=rows)])

    def build_import_template(self) -> bytes:
        """生成用户导入模板：数据表含表头与一行示例，另附填写说明表。"""
        example = (
            "zhangsan",
            "Password123!",
            "张三",
            "zhangsan@example.com",
            "",
            "",
        )
        notes = [
            (
                IMPORT_USERNAME,
                "是",
                "3~50 位，字母开头，可含字母、数字、下划线、点和短横线；不能与已有用户重复",
            ),
            (
                IMPORT_PASSWORD,
                "是",
                "8~128 位且不含空白，大写字母、小写字母、数字、特殊字符至少含三种；首次登录须修改",
            ),
            (IMPORT_NICKNAME, "否", "最多 50 个字符"),
            (IMPORT_EMAIL, "否", "合法邮箱地址；不能与已有用户重复"),
            (IMPORT_DEPT_CODE, "否", "填写组织架构中已存在的部门编码；须在操作者数据权限范围内"),
            (
                IMPORT_ROLE_CODES,
                "否",
                "填写已存在的角色编码，多个用英文逗号分隔；不能包含操作者自身不具备的权限",
            ),
            ("说明", "-", "示例行请按实际数据替换或删除；任一数据行校验失败时整个文件都不会导入"),
        ]
        return build_excel_workbook(
            [
                SheetSpec(
                    title="导入数据",
                    headers=_IMPORT_COLUMNS,
                    rows=[example],
                ),
                SheetSpec(
                    title="填写说明",
                    headers=("字段", "是否必填", "说明"),
                    rows=notes,
                ),
            ]
        )

    async def import_users(self, *, content: bytes, filename: str, actor: User) -> UserImportResult:
        """解析并批量导入用户：先全量校验，存在任何错误则不写入，全部通过才一次性提交。"""
        settings = get_settings()
        if not filename.lower().endswith(".xlsx"):
            raise AppError(
                ErrorCode.FILE_TYPE_NOT_ALLOWED, "仅支持上传 .xlsx 文件", status_code=415
            )
        if len(content) > settings.max_upload_bytes:
            raise AppError(ErrorCode.FILE_TOO_LARGE, "文件超过服务器允许大小", status_code=413)
        if not content:
            raise AppError(ErrorCode.BAD_REQUEST, "上传的文件为空", status_code=400)

        try:
            headers, raw_rows = read_rows(content, max_rows=settings.import_max_rows)
        except ExcelLimitError as exc:
            raise AppError(ErrorCode.BAD_REQUEST, str(exc), status_code=400) from exc
        except ExcelFormatError as exc:
            raise AppError(ErrorCode.BAD_REQUEST, str(exc), status_code=400) from exc

        header_index = self._map_import_headers(headers)
        if not raw_rows:
            raise AppError(ErrorCode.BAD_REQUEST, "Excel 中没有可导入的数据行", status_code=400)

        row_cells = [
            (row_number, self._extract_row_cells(values, header_index))
            for row_number, values in raw_rows
        ]
        prepared, errors = await self._validate_import_rows(row_cells, actor)
        if errors:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                "导入数据存在错误，未导入任何数据",
                status_code=422,
                data={
                    "total_rows": len(raw_rows),
                    "created": 0,
                    "row_errors": [error.model_dump() for error in errors],
                },
            )

        # Argon2 哈希耗时较高，限制并发并放到线程池，避免阻塞事件循环
        semaphore = asyncio.Semaphore(_HASH_CONCURRENCY)

        async def _hash(password: str) -> str:
            async with semaphore:
                return await asyncio.to_thread(hash_password, password)

        hashed_passwords = await asyncio.gather(
            *(_hash(payload.password) for payload, _, _ in prepared)
        )
        for (payload, roles, department), hashed in zip(prepared, hashed_passwords, strict=True):
            self.session.add(
                self._new_user_entity(payload, roles, department, hashed_password=hashed)
            )
        await commit_or_conflict(self.session, "导入失败：用户名或邮箱已存在")
        return UserImportResult(total_rows=len(raw_rows), created=len(prepared), errors=[])

    @staticmethod
    def _map_import_headers(headers: list[str]) -> dict[str, int]:
        """按表头名称映射列索引；忽略多余列，缺少必填列或表头重复时报 400。"""
        header_index: dict[str, int] = {}
        for index, raw in enumerate(headers):
            name = raw.strip().rstrip("*").strip()
            if not name:
                continue
            if name in header_index:
                raise AppError(ErrorCode.BAD_REQUEST, f"表头重复：{name}", status_code=400)
            header_index[name] = index
        missing = [name for name in _REQUIRED_IMPORT_COLUMNS if name not in header_index]
        if missing:
            raise AppError(
                ErrorCode.BAD_REQUEST,
                "模板缺少必填列：" + "、".join(missing),
                status_code=400,
            )
        return header_index

    @staticmethod
    def _extract_row_cells(values: list[object], header_index: dict[str, int]) -> dict[str, str]:
        """从一行单元格中按已知列名取出文本值，缺失列按空字符串处理。"""
        cells: dict[str, str] = {}
        for name in _IMPORT_COLUMNS:
            index = header_index.get(name)
            cells[name] = (
                _cell_text(values[index]) if index is not None and index < len(values) else ""
            )
        return cells

    @staticmethod
    def _parse_role_codes(text: str) -> list[str]:
        if not text:
            return []
        codes = [part.strip() for part in _ROLE_CODE_SEPARATOR.split(text)]
        return list(dict.fromkeys(code for code in codes if code))

    async def _validate_import_rows(
        self, row_cells: list[tuple[int, dict[str, str]]], actor: User
    ) -> tuple[list[tuple[UserCreate, list[Role], Department | None]], list[UserImportError]]:
        """批量预加载引用数据后逐行校验，返回 (可创建行, 全部错误)。"""
        seen_usernames: set[str] = set()
        seen_emails: set[str] = set()
        for _, cells in row_cells:
            if cells[IMPORT_USERNAME]:
                seen_usernames.add(cells[IMPORT_USERNAME])
            if cells[IMPORT_EMAIL]:
                seen_emails.add(cells[IMPORT_EMAIL])

        existing_usernames = await self.users.existing_usernames(list(seen_usernames))
        existing_emails = await self.users.existing_emails(list(seen_emails))
        dept_codes = {cells[IMPORT_DEPT_CODE] for _, cells in row_cells if cells[IMPORT_DEPT_CODE]}
        role_codes: set[str] = set()
        for _, cells in row_cells:
            role_codes.update(self._parse_role_codes(cells[IMPORT_ROLE_CODES]))
        departments_by_code = {
            dept.code: dept for dept in await self.departments.list_by_codes(list(dept_codes))
        }
        roles_by_code = {
            role.code: role for role in await self.roles.get_by_codes(list(role_codes))
        }
        scope_filter = await build_user_scope_filter(actor, self.departments)
        allowed_depts = allowed_dept_ids(scope_filter)

        file_seen_usernames: set[str] = set()
        file_seen_emails: set[str] = set()
        file_role_permission_cache: dict[tuple[str, ...], str | None] = {}
        prepared: list[tuple[UserCreate, list[Role], Department | None]] = []
        errors: list[UserImportError] = []

        for row_number, cells in row_cells:
            row_errors: list[UserImportError] = []

            def add_error(
                field: str | None,
                message: str,
                _row: int = row_number,
                _errors: list[UserImportError] = row_errors,
            ) -> None:
                _errors.append(UserImportError(row=_row, field=field, message=message))

            username = cells[IMPORT_USERNAME]
            email = cells[IMPORT_EMAIL]
            dept_code = cells[IMPORT_DEPT_CODE]
            parsed_role_codes = self._parse_role_codes(cells[IMPORT_ROLE_CODES])

            if username:
                if username in file_seen_usernames:
                    add_error(IMPORT_USERNAME, "文件内用户名重复")
                file_seen_usernames.add(username)
                if username in existing_usernames:
                    add_error(IMPORT_USERNAME, "用户名已存在")
            if email:
                if email in file_seen_emails:
                    add_error(IMPORT_EMAIL, "文件内邮箱重复")
                file_seen_emails.add(email)
                if email in existing_emails:
                    add_error(IMPORT_EMAIL, "邮箱已被使用")

            department: Department | None = None
            if dept_code:
                department = departments_by_code.get(dept_code)
                if department is None:
                    add_error(IMPORT_DEPT_CODE, f"部门编码不存在：{dept_code}")
                elif allowed_depts is not None and department.id not in allowed_depts:
                    add_error(IMPORT_DEPT_CODE, "当前数据权限不允许操作该部门")

            missing_roles = [code for code in parsed_role_codes if code not in roles_by_code]
            roles: list[Role] = []
            if missing_roles:
                add_error(IMPORT_ROLE_CODES, "角色编码不存在：" + "、".join(missing_roles))
            else:
                roles = [roles_by_code[code] for code in parsed_role_codes]
                cache_key = tuple(parsed_role_codes)
                if cache_key not in file_role_permission_cache:
                    required_codes = {
                        permission.code for role in roles for permission in role.permissions
                    }
                    try:
                        ensure_permissions_cover(actor, required_codes, "分配这些角色")
                        file_role_permission_cache[cache_key] = None
                    except AppError as exc:
                        file_role_permission_cache[cache_key] = exc.message
                cached_error = file_role_permission_cache[cache_key]
                if cached_error:
                    add_error(IMPORT_ROLE_CODES, cached_error)

            try:
                payload = UserCreate(
                    username=username,
                    password=cells[IMPORT_PASSWORD],
                    nickname=cells[IMPORT_NICKNAME] or None,
                    email=email or None,
                    role_ids=[role.id for role in roles],
                    dept_id=department.id if department else None,
                )
            except ValidationError as exc:
                for item in exc.errors():
                    field_name = str(item["loc"][0]) if item["loc"] else None
                    message = str(item["msg"]).removeprefix("Value error, ")
                    add_error(_FIELD_LABELS.get(field_name, field_name), message)
            else:
                if not row_errors:
                    prepared.append((payload, roles, department))

            errors.extend(row_errors)
        return prepared, errors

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
