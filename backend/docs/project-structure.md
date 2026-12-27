# 后端结构与代码组织

本文说明 `backend/` 内各目录、文件的职责，以及修改代码时应放在哪一层。目标是让业务模块持续增加时，仍然保持依赖方向清晰、事务边界明确、鉴权规则集中。前端位于仓库的 `../frontend`，整体启动说明见仓库根目录 `README.md`。

## 1. 设计原则

1. **按职责分层，而不是按 CRUD 堆在一个文件里**：路由只绑定参数，业务规则在 service，SQL 在 repository，表结构在 model。
2. **依赖方向单一**：`api → services → repositories → models/db`；`schemas` 负责边界数据形状；`core` 和 `utils` 不依赖业务模块。
3. **事务边界在 service**：repository 只执行语句、不提交；service 完成全部校验后统一 `commit`，异常时回滚。
4. **鉴权分两层**：路由依赖回答“有没有这个功能权限”，service 回答“能不能操作这条数据/能不能授出这些权限”。
5. **异步不隐式 IO**：ORM 关系全部 `lazy="raise"`，需要的关联必须显式 `selectinload`，避免在序列化或模板渲染时触发异步懒加载异常。
6. **数据库约束是最后一道防线**：service 先查重改善提示，提交时仍捕获 `IntegrityError` 转为 409。

## 2. 分层与依赖方向

```text
                 ┌──────────────────────────────┐
HTTP 请求 ──────▶│ api/                         │  参数绑定、鉴权依赖、response_model
                 │ router / deps / responses    │  不写业务规则，不直接查库
                 └──────────────┬───────────────┘
                                │ 调用
                                ▼
                 ┌──────────────────────────────┐
                 │ services/                    │  业务规则、越权校验、事务提交
                 │ auth / user / role / common  │  抛出 AppError 表达可预期失败
                 └───────┬──────────────┬───────┘
                         │              │ 使用入参/出参模型
                         ▼              ▼
        ┌──────────────────────┐   ┌──────────────────────┐
        │ repositories/        │   │ schemas/             │
        │ 查询构造、预加载关系   │   │ Pydantic 边界校验    │
        └──────────┬───────────┘   └──────────────────────┘
                   ▼
        ┌──────────────────────┐   ┌──────────────────────┐
        │ models/ + db/        │◀──│ core/                │
        │ ORM 映射、引擎、会话   │   │ 配置/安全/异常/日志   │
        └──────────────────────┘   └──────────────────────┘
```

| 层 | 应该做 | 不应该做 |
| --- | --- | --- |
| `api/` | 声明路径、Query/Path/Body 参数、权限依赖、`response_model`；调用一个 service 方法并包装成功响应 | 拼 SQL、写 if/else 业务规则、手动开事务 |
| `schemas/` | 字段类型、长度/格式校验、区分“未传”和“传 null”、定义出参形状 | 查数据库、判断角色或权限 |
| `services/` | 业务前置条件、数据级鉴权、调用多个 repository、提交/回滚事务、抛 `AppError` | 构造 `JSONResponse`、读 `Request`、依赖 FastAPI |
| `repositories/` | 构造 `select/delete`、分页过滤、`selectinload` 预加载、返回 ORM 对象或元组 | `commit`、判断“能不能删”、格式化响应 |
| `models/` | 表名、列、索引、外键、关系映射、少量计算属性 | 查询其他表、调用外部服务、处理 HTTP |
| `core/` | 配置、JWT/密码哈希、异常体系、日志、request_id、权限码常量 | 依赖具体业务 service 或路由 |
| `db/` | Declarative Base、引擎与 Session 工厂、建库工具 | 业务查询 |
| `utils/` | 无状态、可单测的小工具（如 UTC 时间） | 依赖数据库或全局请求状态 |

> 说明：`api/deps.py` 是“装配点”，会同时导入 service、配置和数据库 Session；`app/main.py` 是组合根。这两个位置出现跨层引用是正常的。

## 3. 目录与文件说明

```text
backend/
├── app/                              # 应用源码
│   ├── main.py                       # create_app()：装配日志、CORS、request_id 中间件、异常处理器、路由和 lifespan
│   ├── core/                         # 与业务无关的基础设施
│   │   ├── config.py                 # pydantic-settings 配置模型、环境校验、派生测试库 URL
│   │   ├── security.py               # Argon2 密码哈希、JWT 签发/解析与类型校验
│   │   ├── exceptions.py             # ErrorCode、AppError、五类全局异常处理器
│   │   ├── logging.py                # 日志格式与 RequestIdFilter（用 ContextVar 传递 request_id）
│   │   ├── middleware.py             # 纯 ASGI 请求上下文中间件：request_id、客户端 IP/UA ContextVar、访问日志
│   │   ├── audit.py                  # 操作日志中间件：采集写请求、脱敏摘要并写 sys_operation_log
│   │   └── permissions.py            # Perm 权限码常量、权限种子定义、内置角色编码
│   ├── db/                           # 数据库基础设施
│   │   ├── base.py                   # DeclarativeBase、约束命名规范、MySQL 表参数、时间戳 Mixin
│   │   ├── session.py                # 全局异步 engine 与 SessionLocal；测试环境使用 NullPool
│   │   └── database_admin.py         # 幂等建库（utf8mb4），被建库脚本和测试复用
│   ├── models/                       # SQLAlchemy ORM 模型
│   │   ├── user.py                   # sys_user（含 token_version/锁定/改密标记）、sys_user_role、permission_codes
│   │   ├── auth.py                   # sys_token_blacklist、sys_captcha
│   │   ├── role.py                   # sys_role、sys_role_permission 及关系
│   │   ├── permission.py             # sys_permission 权限项
│   │   ├── file.py                   # sys_file 文件元数据（storage_key 定位物理内容）
│   │   ├── log.py                    # sys_operation_log、sys_login_log 审计日志（用户快照无外键）
│   │   ├── menu.py                   # sys_menu 目录/菜单/按钮树
│   │   ├── department.py             # sys_department 部门树（parent_id 自关联）
│   │   ├── config.py                 # sys_config 系统配置
│   │   └── dict.py                   # sys_dict_type、sys_dict_item 数据字典
│   ├── schemas/                      # Pydantic 请求/响应模型（不含业务规则）
│   │   ├── common.py                 # 泛型 ApiResponse[T]、PageResult[T]
│   │   ├── auth.py                   # 登录、刷新、令牌响应
│   │   ├── user.py                   # 用户创建/局部更新/重置密码/输出
│   │   ├── role.py                   # 角色创建/局部更新/输出/精简信息
│   │   ├── permission.py             # 权限项输出
│   │   ├── file.py                   # 文件输出与上传限制选项
│   │   ├── log.py                    # 操作日志/登录日志输出
│   │   ├── menu.py                   # 菜单树/选项输入输出
│   │   ├── department.py             # 部门树/选项输入输出
│   │   ├── config.py                 # 系统配置输入/输出
│   │   ├── dict.py                   # 字典类型/字典项输入/输出
│   │   └── health.py                 # 健康检查输出
│   ├── repositories/                 # 数据访问（只组织查询，不提交事务）
│   │   ├── base.py                   # 泛型基类：add/delete
│   │   ├── user.py                   # 用户查询、分页过滤、唯一性/超管计数、Core DELETE
│   │   ├── auth.py                   # 令牌黑名单与验证码读写
│   │   ├── role.py                   # 角色查询、批量加载权限、占用统计、Core DELETE
│   │   ├── permission.py             # 权限项只读查询
│   │   ├── file.py                   # 文件分页筛选、按 ID 查询与删除
│   │   ├── log.py                    # 操作日志/登录日志分页筛选
│   │   ├── menu.py                   # 菜单树查询、路径唯一性、后代集合、Core DELETE
│   │   ├── data_scope.py             # 行级数据权限条件构造（DataScopeFilter）
│   │   ├── department.py             # 部门树查询、后代集合、占用统计、Core DELETE
│   │   ├── config.py                 # 配置分页筛选、按 key 查询、公开配置
│   │   └── dict.py                   # 字典类型/字典项查询与 Core DELETE
│   ├── services/                     # 业务规则与事务边界
│   │   ├── common.py                 # commit_or_conflict 事务提交兜底、非超管权限范围校验
│   │   ├── auth.py                   # 登录/锁定/验证码/刷新轮换/登出/改密/令牌校验
│   │   ├── captcha.py                # SVG 验证码生成与一次性校验
│   │   ├── user.py                   # 用户 CRUD、角色分配、停用/重置密码、超管保护
│   │   ├── role.py                   # 角色 CRUD、授权范围校验、内置角色与占用保护
│   │   ├── file.py                   # 上传校验与流式落盘、下载前置校验、删除一致性
│   │   ├── log.py                    # record_login_log 独立事务写入、日志分页查询
│   │   ├── menu.py                   # 菜单树构建、按权限过滤、类型/父级/成环校验与删除保护
│   │   ├── data_scope.py             # 有效范围解析、部门后代集合、可访问性判断
│   │   ├── department.py             # 部门树构建、成环校验、删除保护
│   │   ├── config.py                 # 配置 CRUD、按类型校验值、内置保护、公开配置
│   │   └── dict.py                   # 字典类型/字典项 CRUD、按编码读取启用项
│   ├── storage/                      # 文件内容存储层（与业务无关）
│   │   ├── base.py                   # StorageBackend 协议与 StorageError
│   │   ├── local.py                  # LocalStorage：原子写入、流式读取、路径穿越防护
│   │   ├── naming.py                 # 文件名清理、存储 key、扩展名→MIME、预览判断
│   │   └── factory.py                # 按 STORAGE_BACKEND 创建存储实现
│   ├── api/                          # HTTP 接口层
│   │   ├── deps.py                   # get_db、get_current_user、require_permissions、分页、service 依赖
│   │   ├── responses.py              # success(data, request) 统一成功响应
│   │   ├── router.py                 # 汇总版本路由
│   │   └── v1/
│   │       ├── __init__.py           # 注册各业务 router
│   │       ├── health.py             # GET /health（真实查询数据库）
│   │       ├── auth.py               # /auth/login、/refresh、/me
│   │       ├── users.py              # 用户 CRUD、重置密码
│   │       ├── roles.py              # 角色 CRUD
│   │       ├── permissions.py        # 权限项列表
│   │       ├── files.py              # 文件上传、列表、详情、下载/预览、删除
│   │       ├── logs.py               # 操作日志/登录日志分页查询
│   │       ├── departments.py        # 部门树/选项与部门 CRUD
│   │       ├── menus.py              # 菜单树/当前用户菜单与菜单 CRUD
│   │       ├── configs.py            # 系统配置 CRUD 与公开配置
│   │       └── dicts.py              # 数据字典类型/字典项 CRUD 与按编码读取
│   └── utils/
│       ├── time.py                   # utcnow()/to_naive_utc()：UTC 朴素时间工具
│       └── masking.py                # 审计摘要脱敏：递归替换敏感字段、query 脱敏、截断
├── alembic/                          # 数据库迁移
│   ├── env.py                        # 复用应用配置获取连接串，导入全部模型供 autogenerate
│   ├── script.py.mako                # 迁移文件模板
│   └── versions/                     # 版本化迁移脚本（已生成的不要直接修改）
├── scripts/                          # 一次性/运维脚本（可独立执行）
│   ├── create_database.py            # 创建开发库与测试库，不建表
│   └── seed.py                       # 幂等写入权限、内置角色、首个超级管理员
├── tests/                            # 集成测试，只连接 *_test 库
│   ├── conftest.py                   # 切换测试环境变量、建表/清表、HTTP 客户端 fixture
│   ├── helpers.py                    # 造用户、登录、构造认证头的测试辅助函数
│   └── test_*.py                     # 健康与令牌、权限校验、管理流程、保护规则
├── docs/
│   └── project-structure.md          # 本文
├── alembic.ini                       # Alembic 配置（连接串仅占位，中文会受本地编码影响，保持 ASCII）
├── pyproject.toml                    # 依赖、dev 依赖、ruff/pytest 配置
├── .env / .env.example               # 本地真实配置（忽略提交）/ 配置模板
├── .gitignore                        # 忽略 .env、缓存、IDE 等文件
├── main.py                           # 后端根目录便捷入口：仅导出 app.main:app 供 PyCharm 运行
└── README.md                         # 快速开始、接口、迁移、测试与安全说明
```

`__pycache__/`、`.pytest_cache/`、`.ruff_cache/`、`*.egg-info/` 等为工具生成物，已忽略且不属于源码结构。

## 4. 一次请求如何流转

### 4.1 带认证的写请求

以 `POST /api/v1/users` 为例：

1. `RequestContextMiddleware` 生成或校验 `X-Request-ID`，写入 `request.state` 与 `ContextVar`。
2. FastAPI 解析路由，执行依赖：`get_db` 打开会话 → `get_current_user` 解析 access token 并实时加载用户及角色/权限 → `require_permissions("user:create")` 判断入口权限。
3. `UserCreate` 在进入路由前完成字段格式校验；校验失败由 `RequestValidationError` 处理器转为 422 统一响应。
4. 路由调用 `UserService.create_user(payload, actor)`。
5. service 依次检查超管身份、用户名/邮箱唯一性、角色是否存在、操作者是否拥有所分配角色的全部权限，然后添加用户并 `commit_or_conflict` 提交。
6. repository 构造查询/写入；`get_user` 重新读取时会 `populate_existing`，确保返回的响应包含刚写入的角色权限。
7. 路由用 `UserOut.model_validate(...)` 转成出参，`success()` 包装为统一信封；中间件在响应发出前写入 `X-Request-ID`，响应结束后记录访问日志。

### 4.2 失败路径

- **预期业务失败**：service 抛 `AppError`，`_app_error_handler` 按 `status_code` 输出统一错误体。
- **数据库并发冲突**：`commit_or_conflict` 捕获 `IntegrityError`，先回滚再转成 409；未被 service 捕获的由全局处理器兜底。
- **未知异常**：`_unhandled_error_handler` 记录堆栈和 request_id，对外只返回通用 500；仅 `DEBUG=true` 附带异常摘要。
- **会话清理**：请求异常向上冒泡时，`get_db` 负责回滚，退出 `async with` 时关闭会话；`lifespan` 退出时释放整个连接池。

## 5. 数据模型与鉴权边界

```text
sys_user ──< sys_user_role >── sys_role ──< sys_role_permission >── sys_permission
```

- 用户的权限码 = 所有绑定角色所拥有的权限码并集（`User.permission_codes`），超级管理员 `is_superuser=true` 直接绕过权限码。
- 关联表外键均为 `ON DELETE CASCADE`。仓库层删除用户/角色时使用 Core `DELETE`，由数据库清理关联行，避免 ORM 与级联重复删除。
- 三层保护各司其职：
  1. **功能入口**：路由 `require_permissions(...)`；
  2. **数据与授权范围**：`ensure_permissions_cover` 阻止授出操作者自己没有的权限；最后一个可用超管、内置角色、不能操作自己等规则在 service；
  3. **存储一致性**：唯一约束、非空约束、外键级联。

## 6. 常见修改应该放在哪里

| 需求 | 修改位置与顺序 |
| --- | --- |
| 新增一个业务模块 | `models` 建表 → 生成迁移 → `schemas` 定义入参/出参 → `repositories` 写查询 → `services` 写规则与事务 → `api/v1` 加路由 → 在 `v1/__init__.py` 注册 → `tests` 补流程测试 |
| 新增一个权限项 | `core/permissions.py` 增加 `Perm` 常量和 `PermissionDefinition` → 执行 `scripts/seed.py` → 在目标路由挂 `require_permissions` → 角色配置页面可分配 |
| 新增错误码 | 在 `core/exceptions.py` 的 `ErrorCode` 登记，再在 service 抛 `AppError(code, message, status_code=...)` |
| 新增配置项 | 在 `Settings` 增加字段并在 `.env.example` 说明；生产必须满足的安全条件放入 `validate_security_settings` |
| 修改表结构 | 改 `models` → `alembic revision --autogenerate -m "..."` → 人工审查生成脚本 → `alembic upgrade head` |
| 新增全局请求处理 | 优先扩展现有 `RequestContextMiddleware` 或 `create_app` 装配；不要在路由内重复生成 request_id |

## 7. 编码与注释约定

- **模块文档字符串**说明“这一层/这个文件解决什么问题、不做什么”，而不是逐个翻译 import。
- **类与方法文档字符串**记录业务约束、事务/权限边界和副作用；参数与返回类型由类型注解表达，不在 docstring 里重复签名。
- **行内注释只解释“为什么”**：例如为何使用 `populate_existing`、为何用 Core DELETE 走外键级联、为何用 `exclude_unset`、为何执行等时密码校验。显而易见的赋值和流程不写注释。
- **异步关系必须显式加载**：新增返回 ORM 对象的查询时，确认 service 与 schema 会访问哪些关系，并在 repository 中加 `selectinload`。
- **时间统一为 UTC**：数据库 `DATETIME` 存 UTC 朴素时间，由 `utcnow()` 生成；不要在业务代码中混用本地时间。
- **输入校验和业务校验分开**：格式与空值规则放 Pydantic，唯一性/存在性/权限范围放 service。
- **测试与开发库隔离**：测试只通过 `tests/conftest.py` 切换到 `*_test` 库，禁止绕过 fixture 对开发库做写操作。
