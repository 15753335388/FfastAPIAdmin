"""数据权限范围解析与校验。

范围取用户所有角色中最宽的一项（all > dept_and_children > dept > self），
超级管理员始终为 all。解析结果以 DataScopeFilter 传给 repository 过滤。
"""

from app.models.user import User
from app.repositories.data_scope import DataScopeFilter
from app.repositories.department import DepartmentRepository

SCOPE_PRIORITY = {"self": 0, "dept": 1, "dept_and_children": 2, "all": 3}


def resolve_scope_name(user: User) -> str:
    """返回用户的有效数据范围名称；访问 user.roles 前需已预加载角色。"""
    if user.is_superuser:
        return "all"
    scopes = [role.data_scope for role in user.roles]
    if not scopes:
        return "self"
    if "all" in scopes:
        return "all"
    return max(scopes, key=lambda scope: SCOPE_PRIORITY.get(scope, 0))


async def build_user_scope_filter(user: User, departments: DepartmentRepository) -> DataScopeFilter:
    """构建用户管理查询使用的数据范围快照，按需计算本部门及后代部门 ID。"""
    scope = resolve_scope_name(user)
    dept_id = user.dept_id
    dept_ids: frozenset[int] = frozenset()
    if scope == "dept_and_children" and dept_id is not None:
        dept_ids = frozenset(await departments.get_descendant_ids(dept_id))
    return DataScopeFilter(
        scope=scope,
        actor_id=user.id,
        dept_id=dept_id,
        dept_ids=dept_ids,
    )


def allowed_dept_ids(scope_filter: DataScopeFilter) -> set[int] | None:
    """返回该范围允许操作的部门 ID 集合；None 表示全部部门。"""
    if scope_filter.scope == "all":
        return None
    if scope_filter.scope == "self":
        return {scope_filter.dept_id} if scope_filter.dept_id is not None else set()
    if scope_filter.scope == "dept":
        return {scope_filter.dept_id} if scope_filter.dept_id is not None else set()
    return set(scope_filter.dept_ids)


def can_access_user(scope_filter: DataScopeFilter, target: User) -> bool:
    """判断目标用户是否位于当前数据范围内。"""
    if scope_filter.scope == "all":
        return True
    if scope_filter.scope == "self":
        return target.id == scope_filter.actor_id
    if scope_filter.scope == "dept":
        if scope_filter.dept_id is None:
            return target.id == scope_filter.actor_id
        return target.dept_id == scope_filter.dept_id
    if scope_filter.scope == "dept_and_children":
        return target.id == scope_filter.actor_id or (
            bool(scope_filter.dept_ids) and target.dept_id in scope_filter.dept_ids
        )
    return target.id == scope_filter.actor_id
