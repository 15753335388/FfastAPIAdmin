"""权限码常量与权限种子定义。

权限码只描述后端能力（`资源:操作`），角色与用户的绑定关系存于数据库；
这里的定义同时供路由依赖和种子脚本使用，避免两处字符串不一致。
"""

from dataclasses import dataclass


class Perm:
    """路由与 service 引用的权限码常量。"""

    USER_LIST = "user:list"
    USER_READ = "user:read"
    USER_CREATE = "user:create"
    USER_UPDATE = "user:update"
    USER_DELETE = "user:delete"
    USER_RESET_PASSWORD = "user:reset_password"
    ROLE_LIST = "role:list"
    ROLE_READ = "role:read"
    ROLE_CREATE = "role:create"
    ROLE_UPDATE = "role:update"
    ROLE_DELETE = "role:delete"
    PERMISSION_LIST = "permission:list"


@dataclass(frozen=True)
class PermissionDefinition:
    """一条可幂等写入 sys_permission 的权限元数据。"""

    code: str
    name: str
    description: str


SUPER_ADMIN_ROLE_CODE = "super_admin"
SUPER_ADMIN_ROLE_NAME = "超级管理员"

# 新增权限项后需同步执行 scripts/seed.py，让已有环境补齐数据
PERMISSION_DEFINITIONS: tuple[PermissionDefinition, ...] = (
    PermissionDefinition(Perm.USER_LIST, "用户列表", "查看用户列表"),
    PermissionDefinition(Perm.USER_READ, "用户详情", "查看用户详情"),
    PermissionDefinition(Perm.USER_CREATE, "创建用户", "创建后台用户"),
    PermissionDefinition(Perm.USER_UPDATE, "编辑用户", "编辑用户资料、角色和启用状态"),
    PermissionDefinition(Perm.USER_DELETE, "删除用户", "删除后台用户"),
    PermissionDefinition(Perm.USER_RESET_PASSWORD, "重置密码", "重置其他用户的登录密码"),
    PermissionDefinition(Perm.ROLE_LIST, "角色列表", "查看角色列表"),
    PermissionDefinition(Perm.ROLE_READ, "角色详情", "查看角色详情"),
    PermissionDefinition(Perm.ROLE_CREATE, "创建角色", "创建角色"),
    PermissionDefinition(Perm.ROLE_UPDATE, "编辑角色", "编辑角色及分配权限"),
    PermissionDefinition(Perm.ROLE_DELETE, "删除角色", "删除角色"),
    PermissionDefinition(Perm.PERMISSION_LIST, "权限列表", "查看可分配的权限项"),
)

PERMISSION_CODES: tuple[str, ...] = tuple(item.code for item in PERMISSION_DEFINITIONS)
