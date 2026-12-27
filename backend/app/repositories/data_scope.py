"""行级数据权限过滤组件。

把“全部/本部门/本部门及下级/仅本人”翻译为 SQLAlchemy 条件，供 repository
在分页查询与计数时统一注入，避免过滤规则散落在各个 service。
"""

from dataclasses import dataclass, field

from sqlalchemy import or_
from sqlalchemy.sql.elements import ColumnElement

from app.models.user import User


@dataclass(frozen=True)
class DataScopeFilter:
    """一次查询使用的数据范围快照；dept_ids 仅在 dept_and_children 时使用。"""

    scope: str
    actor_id: int
    dept_id: int | None = None
    dept_ids: frozenset[int] = field(default_factory=frozenset)


def user_scope_conditions(scope_filter: DataScopeFilter | None) -> list[ColumnElement[bool]]:
    """生成用户表的行级过滤条件；scope_filter 为 None 或 all 时不过滤。"""
    if scope_filter is None or scope_filter.scope == "all":
        return []

    actor_condition = User.id == scope_filter.actor_id
    if scope_filter.scope == "self":
        return [actor_condition]

    if scope_filter.scope == "dept":
        if scope_filter.dept_id is None:
            # 操作者未归属任何部门时退化为仅本人可见，避免越权
            return [actor_condition]
        return [User.dept_id == scope_filter.dept_id]

    if scope_filter.scope == "dept_and_children":
        if not scope_filter.dept_ids:
            return [actor_condition]
        return [or_(User.dept_id.in_(scope_filter.dept_ids), actor_condition)]

    return [actor_condition]
