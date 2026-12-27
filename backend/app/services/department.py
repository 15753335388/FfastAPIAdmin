"""组织架构业务规则：部门树构建、父级成环校验与删除保护。"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, ErrorCode
from app.models.department import Department
from app.repositories.department import DepartmentRepository
from app.schemas.department import (
    DepartmentCreate,
    DepartmentOptionOut,
    DepartmentOut,
    DepartmentUpdate,
)
from app.services.common import commit_or_conflict


class DepartmentService:
    """部门管理服务；写方法自行提交事务。"""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.departments = DepartmentRepository(session)

    async def list_tree(self) -> list[DepartmentOut]:
        """返回按 sort、id 排序的部门树。"""
        departments = await self.departments.list_all()
        nodes = {item.id: DepartmentOut.model_validate(item) for item in departments}
        roots: list[DepartmentOut] = []
        for item in departments:
            node = nodes[item.id]
            if item.parent_id is not None and item.parent_id in nodes:
                nodes[item.parent_id].children.append(node)
            else:
                roots.append(node)

        def sort_recursive(items: list[DepartmentOut]) -> None:
            items.sort(key=lambda item: (item.sort, item.id))
            for child in items:
                sort_recursive(child.children)

        sort_recursive(roots)
        return roots

    async def list_options(self) -> list[DepartmentOptionOut]:
        """返回启用部门的扁平选项，供用户表单下拉使用。"""
        departments = await self.departments.list_enabled()
        return [DepartmentOptionOut.model_validate(item) for item in departments]

    async def get_department(self, department_id: int) -> Department:
        department = await self.departments.get_by_id(department_id)
        if department is None:
            raise AppError(ErrorCode.NOT_FOUND, "部门不存在", status_code=404)
        return department

    async def _ensure_parent_valid(
        self, parent_id: int | None, *, self_id: int | None = None
    ) -> None:
        if parent_id is None:
            return
        if self_id is not None and parent_id == self_id:
            raise AppError(ErrorCode.BAD_REQUEST, "上级部门不能是自己", status_code=400)
        parent = await self.departments.get_by_id(parent_id)
        if parent is None:
            raise AppError(ErrorCode.BAD_REQUEST, "上级部门不存在", status_code=400)
        if self_id is not None:
            descendants = await self.departments.get_descendant_ids(self_id)
            if parent_id in descendants:
                raise AppError(
                    ErrorCode.BAD_REQUEST, "上级部门不能是自己的下级部门", status_code=400
                )

    async def create_department(self, payload: DepartmentCreate) -> Department:
        await self._ensure_parent_valid(payload.parent_id)
        if await self.departments.code_exists(payload.code):
            raise AppError(ErrorCode.CONFLICT, "部门编码已存在", status_code=409)
        department = Department(
            parent_id=payload.parent_id,
            name=payload.name,
            code=payload.code,
            sort=payload.sort,
            leader=payload.leader,
            phone=payload.phone,
            is_enabled=payload.is_enabled,
            description=payload.description,
        )
        await self.departments.add(department)
        await commit_or_conflict(self.session, "部门编码已存在")
        return await self.get_department(department.id)

    async def update_department(self, department_id: int, payload: DepartmentUpdate) -> Department:
        target = await self.get_department(department_id)
        data = payload.model_dump(exclude_unset=True)
        if "parent_id" in data:
            await self._ensure_parent_valid(data["parent_id"], self_id=target.id)
        code = data.get("code")
        if code is not None and code != target.code:
            if await self.departments.code_exists(code, exclude_id=target.id):
                raise AppError(ErrorCode.CONFLICT, "部门编码已存在", status_code=409)
        for field, value in data.items():
            setattr(target, field, value)
        await commit_or_conflict(self.session, "部门编码已存在")
        return await self.get_department(target.id)

    async def delete_department(self, department_id: int) -> None:
        await self.get_department(department_id)
        if await self.departments.count_children(department_id) > 0:
            raise AppError(
                ErrorCode.CONFLICT, "存在下级部门，请先删除或调整下级部门", status_code=409
            )
        if await self.departments.count_users(department_id) > 0:
            raise AppError(
                ErrorCode.CONFLICT, "部门下存在用户，请先调整用户所属部门", status_code=409
            )
        rowcount = await self.departments.delete_by_id(department_id)
        if rowcount == 0:
            await self.session.rollback()
            raise AppError(ErrorCode.NOT_FOUND, "部门不存在", status_code=404)
        await commit_or_conflict(self.session, "部门删除失败，请稍后重试")
