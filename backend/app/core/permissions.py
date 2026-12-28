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
    USER_FORCE_LOGOUT = "user:force_logout"
    USER_EXPORT = "user:export"
    USER_IMPORT = "user:import"
    ROLE_LIST = "role:list"
    ROLE_READ = "role:read"
    ROLE_CREATE = "role:create"
    ROLE_UPDATE = "role:update"
    ROLE_DELETE = "role:delete"
    PERMISSION_LIST = "permission:list"
    FILE_LIST = "file:list"
    FILE_READ = "file:read"
    FILE_UPLOAD = "file:upload"
    FILE_DELETE = "file:delete"
    LOG_LIST = "log:list"
    CONFIG_LIST = "config:list"
    CONFIG_READ = "config:read"
    CONFIG_CREATE = "config:create"
    CONFIG_UPDATE = "config:update"
    CONFIG_DELETE = "config:delete"
    DICT_LIST = "dict:list"
    DICT_READ = "dict:read"
    DICT_CREATE = "dict:create"
    DICT_UPDATE = "dict:update"
    DICT_DELETE = "dict:delete"
    DEPARTMENT_LIST = "department:list"
    DEPARTMENT_READ = "department:read"
    DEPARTMENT_CREATE = "department:create"
    DEPARTMENT_UPDATE = "department:update"
    DEPARTMENT_DELETE = "department:delete"
    MENU_LIST = "menu:list"
    MENU_READ = "menu:read"
    MENU_CREATE = "menu:create"
    MENU_UPDATE = "menu:update"
    MENU_DELETE = "menu:delete"
    TASK_LIST = "task:list"
    TASK_READ = "task:read"
    TASK_RETRY = "task:retry"
    NOTIFICATION_SEND = "notification:send"
    EMAIL_SEND = "email:send"
    OPS_READ = "ops:read"
    OPS_CONFIG = "ops:config"
    OPS_RUN = "ops:run"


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
    PermissionDefinition(Perm.USER_FORCE_LOGOUT, "强制下线", "强制指定用户的所有登录会话失效"),
    PermissionDefinition(Perm.USER_EXPORT, "导出用户", "按当前筛选与数据范围导出用户 Excel"),
    PermissionDefinition(Perm.USER_IMPORT, "导入用户", "下载模板并批量导入用户"),
    PermissionDefinition(Perm.ROLE_LIST, "角色列表", "查看角色列表"),
    PermissionDefinition(Perm.ROLE_READ, "角色详情", "查看角色详情"),
    PermissionDefinition(Perm.ROLE_CREATE, "创建角色", "创建角色"),
    PermissionDefinition(Perm.ROLE_UPDATE, "编辑角色", "编辑角色及分配权限"),
    PermissionDefinition(Perm.ROLE_DELETE, "删除角色", "删除角色"),
    PermissionDefinition(Perm.PERMISSION_LIST, "权限列表", "查看可分配的权限项"),
    PermissionDefinition(Perm.FILE_LIST, "文件列表", "查看文件列表"),
    PermissionDefinition(Perm.FILE_READ, "文件查看", "查看文件详情、下载与预览"),
    PermissionDefinition(Perm.FILE_UPLOAD, "上传文件", "上传文件到文件库"),
    PermissionDefinition(Perm.FILE_DELETE, "删除文件", "删除文件记录及存储内容"),
    PermissionDefinition(Perm.LOG_LIST, "日志列表", "查看操作日志与登录日志"),
    PermissionDefinition(Perm.CONFIG_LIST, "配置列表", "查看系统配置列表"),
    PermissionDefinition(Perm.CONFIG_READ, "配置详情", "查看系统配置详情"),
    PermissionDefinition(Perm.CONFIG_CREATE, "创建配置", "新增系统配置"),
    PermissionDefinition(Perm.CONFIG_UPDATE, "编辑配置", "修改系统配置"),
    PermissionDefinition(Perm.CONFIG_DELETE, "删除配置", "删除非内置系统配置"),
    PermissionDefinition(Perm.DICT_LIST, "字典列表", "查看数据字典类型列表"),
    PermissionDefinition(Perm.DICT_READ, "字典详情", "查看字典类型及字典项"),
    PermissionDefinition(Perm.DICT_CREATE, "创建字典", "新增字典类型或字典项"),
    PermissionDefinition(Perm.DICT_UPDATE, "编辑字典", "修改字典类型或字典项"),
    PermissionDefinition(Perm.DICT_DELETE, "删除字典", "删除字典类型或字典项"),
    PermissionDefinition(Perm.DEPARTMENT_LIST, "部门列表", "查看组织架构部门树"),
    PermissionDefinition(Perm.DEPARTMENT_READ, "部门详情", "查看部门详情"),
    PermissionDefinition(Perm.DEPARTMENT_CREATE, "创建部门", "新增部门"),
    PermissionDefinition(Perm.DEPARTMENT_UPDATE, "编辑部门", "编辑部门及调整上下级"),
    PermissionDefinition(Perm.DEPARTMENT_DELETE, "删除部门", "删除没有下级和用户的部门"),
    PermissionDefinition(Perm.MENU_LIST, "菜单列表", "查看菜单树"),
    PermissionDefinition(Perm.MENU_READ, "菜单详情", "查看菜单详情"),
    PermissionDefinition(Perm.MENU_CREATE, "创建菜单", "新增目录、菜单或按钮"),
    PermissionDefinition(Perm.MENU_UPDATE, "编辑菜单", "编辑菜单及调整上下级"),
    PermissionDefinition(Perm.MENU_DELETE, "删除菜单", "删除没有子节点的非内置菜单"),
    PermissionDefinition(Perm.TASK_LIST, "任务列表", "查看异步任务列表"),
    PermissionDefinition(Perm.TASK_READ, "任务详情", "查看异步任务详情与执行结果"),
    PermissionDefinition(Perm.TASK_RETRY, "重试任务", "重新派发失败的异步任务"),
    PermissionDefinition(
        Perm.NOTIFICATION_SEND, "发送通知", "向用户发送站内通知（可选同时发邮件）"
    ),
    PermissionDefinition(Perm.EMAIL_SEND, "发送邮件", "向任意邮箱地址发送邮件"),
    PermissionDefinition(Perm.OPS_READ, "运维发布查看", "查看流水线运行与脱敏运维配置"),
    PermissionDefinition(Perm.OPS_CONFIG, "运维配置管理", "修改运维配置并同步 GitHub Secrets"),
    PermissionDefinition(
        Perm.OPS_RUN, "触发流水线与运维操作", "触发 CI/CD、重跑流水线、测试连接与应用服务器配置"
    ),
)

PERMISSION_CODES: tuple[str, ...] = tuple(item.code for item in PERMISSION_DEFINITIONS)
