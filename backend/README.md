# FastAPI 管理后台后端

基于 **FastAPI + Pydantic v2 + SQLAlchemy 2（异步）+ MySQL** 的管理后台后端，内置 JWT 认证、基于角色的权限控制（RBAC）、Alembic 迁移、统一响应与异常处理、日志追踪和接口测试。

本目录是前后端仓库的 `backend/` 部分；前端位于 `../frontend`，仓库总览见根目录 `README.md`。

## 环境要求

- 本机 conda 环境 `py3.11`（Python 3.11，路径 `D:/devSoftware/anaconda3/envs/py3.11`）
- 本地 MySQL 8+ / 9+（当前按 MySQL 9.4 验证）
- `backend/.env` 已配置本地连接信息；该文件已被忽略，**不要提交**

## 快速开始

以下命令均在 `backend/` 目录执行：

```bash
conda activate py3.11
cd D:/devWorkSpace/AISpace/faskAPIAdmin/backend

# 1. 安装到现有 conda 环境（含开发依赖）
python -m pip install -e ".[dev]"

# 2. 创建开发库 fask_admin 与测试库 fask_admin_test（utf8mb4，可重复执行）
python scripts/create_database.py

# 3. 建表 / 升级到最新结构
alembic upgrade head

# 4. 初始化权限、内置角色和首个超级管理员
#    密码可在交互终端输入，也可通过环境变量 SEED_ADMIN_PASSWORD 提供
python scripts/seed.py

# 5. 启动开发服务
uvicorn app.main:app --reload

# 6. 启动 Celery worker（需先启动本机 RabbitMQ 服务；Windows 必须加 --pool=solo）
#    本机没有 RabbitMQ 时可在 .env 设置 CELERY_TASK_ALWAYS_EAGER=true 跳过
python -m celery -A app.worker.celery_app:celery_app worker --loglevel=INFO --pool=solo
```

- Swagger：<http://127.0.0.1:8000/docs>
- 健康检查：<http://127.0.0.1:8000/api/v1/health>
- PyCharm 可直接运行 `backend/main.py`（内部导出 `app.main:app`），并将解释器指向 conda `py3.11`、工作目录设为 `backend/`。

首次运行前从 `.env.example` 复制并按需修改配置。数据库密码中的 `@ : / # %` 等字符需要 URL 编码；`CORS_ORIGINS` 使用 JSON 数组格式。

异步任务使用 Celery + RabbitMQ（`CELERY_BROKER_URL`），任务状态保存在 MySQL `sys_task` 表；本地没有 RabbitMQ 时可设置 `CELERY_TASK_ALWAYS_EAGER=true`，任务会在 API 进程内同步执行（便于开发与测试）。邮件默认 `EMAIL_BACKEND=console` 只记录日志，真实发信改为 `smtp` 并配置 `SMTP_*`。

Redis 缓存与分布式支撑：配置 `REDIS_URL`（本地默认 `redis://127.0.0.1:6379/0`，见 `.env.example`）后，令牌黑名单、图形验证码、登录限流由 Redis 承载，公开配置与字典编码读取走缓存，任务重试使用分布式锁；`REDIS_URL` 留空或 Redis 连接失败时自动降级回退 MySQL/跳过缓存/无锁运行，`GET /api/v1/health` 的 `redis` 字段返回 `ok`/`unavailable`/`disabled`。

一致性约定：
- MySQL 是黑名单、配置、字典的最终数据源；Redis 为加速层，逐出/重启后会自动回源。
- 黑名单采用“先写 Redis 再提交 MySQL”（fail closed）：即使数据库提交失败，旧令牌也已失效；未拉黑负缓存 TTL 默认 5 秒（`AUTH_BLACKLIST_NEGATIVE_CACHE_SECONDS`），将故障窗口限制在秒级。
- 配置与字典写操作提交后执行延迟双删（立即删除 + `CACHE_DOUBLE_DELETE_DELAY_SECONDS` 默认 0.5 秒后再次删除），缓解并发读回填旧值导致的长 TTL 脏缓存。
- 同一部署内所有 API 实例必须使用相同的 `REDIS_URL` 配置（同时启用或同时留空），避免部分实例触发缓存失效而其他实例仍命中旧缓存。
- 登录失败计数器允许 Redis 重启后重置（生产 Compose 已开启 AOF）；计数读取失败时回退 MySQL 登录日志统计。

本机 Windows 服务方式安装的 RabbitMQ 默认只启动 AMQP 端口 5672，管理界面需启用插件后访问 <http://localhost:15672>（默认账号 `guest / guest`，仅允许本机访问）：

```bat
:: 以管理员身份执行：启用插件并重启服务（enabled_plugins 位于 %APPDATA%\RabbitMQ）
"D:\devSoftware\RabbitMQ Server\rabbitmq_server-4.4.0\sbin\rabbitmq-plugins.bat" enable rabbitmq_management
net stop RabbitMQ && net start RabbitMQ
```

若命令行报 `Invalid challenge reply`，说明服务（LocalSystem）与当前用户的 Erlang cookie 不一致：以管理员身份把 `C:\Users\<当前用户>\.erlang.cookie` 复制到 `C:\Windows\System32\config\systemprofile\.erlang.cookie` 并重启服务即可。

## 目录结构

```text
backend/
├── app/
│   ├── main.py              # 应用工厂：装配日志、中间件、异常处理、路由与 lifespan
│   ├── core/                # 基础设施：配置、JWT/密码哈希、异常与错误码、日志、request_id、权限码
│   ├── db/                  # Declarative Base、异步引擎与 Session、幂等建库
│   ├── models/              # ORM：用户、角色、权限、文件元数据、操作/登录日志及关联表
│   ├── schemas/             # Pydantic 请求/响应模型与边界校验
│   ├── repositories/        # 查询构造、分页过滤、显式预加载；不提交事务
│   ├── services/            # 业务规则、数据级鉴权、事务边界；失败抛 AppError
│   ├── storage/             # 文件存储抽象：StorageBackend、本地磁盘实现、命名与 MIME 工具
│   ├── api/
│   │   ├── deps.py          # 数据库会话、当前用户、权限、分页和 service 依赖
│   │   ├── responses.py     # 成功响应包装
│   │   └── v1/              # health / auth / users / roles / permissions / files / logs 路由
│   └── utils/               # 无业务依赖的工具（UTC 时间等）
├── alembic/                 # 迁移环境与版本脚本；连接串复用应用配置
├── scripts/                 # 幂等建库、初始化权限/角色/管理员
├── tests/                   # 仅连接独立 *_test 库的集成测试与辅助函数
├── docs/project-structure.md # 分层职责、请求流转、修改指南与注释约定
├── alembic.ini              # Alembic 配置（URL 仅占位）
├── pyproject.toml           # 依赖、ruff 与 pytest 配置
└── main.py                  # PyCharm 便捷入口，导出 app.main:app
```

调用链：`router → service → repository → model`。路由只做参数绑定与鉴权声明，service 负责业务规则、越权校验和提交事务，repository 只组织查询，Pydantic 模型负责输入/输出边界。

完整的逐文件说明、一次请求的流转过程、鉴权边界以及“新增模块/权限/配置时应改哪些文件”，见 [docs/project-structure.md](docs/project-structure.md)。

## 内置接口

所有接口前缀为 `/api/v1`，成功响应统一为：

```json
{"code": 0, "message": "success", "data": {}, "request_id": "..."}
```

| 方法 | 路径 | 说明 | 所需权限 |
| --- | --- | --- | --- |
| GET | `/health` | 健康检查（执行 `SELECT 1`） | 无 |
| POST | `/auth/login` | 账号密码登录（失败达阈值后要求验证码） | 无 |
| GET | `/auth/captcha` | 获取图形验证码 | 无 |
| POST | `/auth/refresh` | 刷新令牌（轮换旧 refresh 并检测重放） | 无 |
| POST | `/auth/logout` | 退出登录，注销当前 access/refresh 令牌 | 登录 |
| POST | `/auth/change-password` | 修改当前用户密码（旧令牌立即失效，需重新登录） | 登录 |
| GET | `/auth/me` | 当前用户信息与权限码 | 登录 |
| GET | `/users` | 用户分页列表，支持 `keyword`、`is_active` | `user:list` |
| GET | `/users/export` | 按筛选与数据范围导出用户 Excel（`.xlsx`） | `user:export` |
| GET | `/users/import-template` | 下载用户导入模板（含填写说明） | `user:import` |
| POST | `/users/import` | 批量导入用户（multipart：`file`，全有或全无；失败时 `data.row_errors` 返回错误行） | `user:import` |
| GET | `/users/{id}` | 用户详情 | `user:read` |
| POST | `/users` | 创建用户并分配角色 | `user:create` |
| PATCH | `/users/{id}` | 编辑资料、角色、启用状态 | `user:update` |
| POST | `/users/{id}/reset-password` | 重置密码（要求下次登录改密并失效旧令牌） | `user:reset_password` |
| POST | `/users/{id}/force-logout` | 强制用户下线 | `user:force_logout` |
| DELETE | `/users/{id}` | 删除用户 | `user:delete` |
| GET | `/roles` | 角色分页列表，支持 `keyword` | `role:list` |
| GET | `/roles/{id}` | 角色详情（含权限） | `role:read` |
| POST | `/roles` | 创建角色并分配权限 | `role:create` |
| PATCH | `/roles/{id}` | 编辑角色及权限 | `role:update` |
| DELETE | `/roles/{id}` | 删除角色 | `role:delete` |
| GET | `/permissions` | 全部权限项 | `permission:list` |
| POST | `/files/upload` | 上传文件（multipart：`file`、可选 `biz_type`） | `file:upload` |
| GET | `/files/upload-options` | 当前大小上限与扩展名白名单 | `file:upload` |
| GET | `/files` | 文件分页列表，支持 `keyword`、`content_type`、`biz_type`、时间范围 | `file:list` |
| GET | `/files/{id}` | 文件元数据详情 | `file:read` |
| GET | `/files/{id}/download` | 下载或预览（`inline=true` 仅限白名单图片/PDF） | `file:read` |
| DELETE | `/files/{id}` | 删除文件记录与物理文件 | `file:delete` |
| GET | `/logs/operations` | 操作日志分页列表（keyword/method/success/时间范围） | `log:list` |
| GET | `/logs/logins` | 登录日志分页列表（keyword/success/时间范围） | `log:list` |
| GET | `/configs` | 系统配置分页列表（keyword/group_name） | `config:list` |
| GET | `/configs/public` | 公开配置键值映射 | 登录 |
| GET | `/configs/{id}` | 配置详情 | `config:read` |
| POST | `/configs` | 创建配置 | `config:create` |
| PATCH | `/configs/{id}` | 编辑配置（key 不可改，内置可改值不可删） | `config:update` |
| DELETE | `/configs/{id}` | 删除非内置配置 | `config:delete` |
| GET | `/dicts` | 字典类型分页列表（keyword/is_enabled） | `dict:list` |
| GET | `/dicts/code/{code}` | 按编码获取启用字典项 | 登录 |
| GET | `/dicts/{id}` | 字典类型详情（含字典项） | `dict:read` |
| POST | `/dicts` | 创建字典类型 | `dict:create` |
| PATCH | `/dicts/{id}` | 编辑字典类型 | `dict:update` |
| DELETE | `/dicts/{id}` | 删除字典类型（级联字典项） | `dict:delete` |
| POST | `/dicts/{id}/items` | 创建字典项 | `dict:create` |
| PATCH | `/dicts/{id}/items/{item_id}` | 编辑字典项 | `dict:update` |
| DELETE | `/dicts/{id}/items/{item_id}` | 删除字典项 | `dict:delete` |
| GET | `/departments` | 部门树 | `department:list` |
| GET | `/departments/options` | 启用部门扁平选项（用户表单下拉） | 登录 |
| GET | `/departments/{id}` | 部门详情 | `department:read` |
| POST | `/departments` | 创建部门 | `department:create` |
| PATCH | `/departments/{id}` | 编辑部门/调整上下级（禁止成环） | `department:update` |
| DELETE | `/departments/{id}` | 删除部门（有下级或用户时 409） | `department:delete` |
| GET | `/menus` | 完整菜单树（目录/菜单/按钮） | `menu:list` |
| GET | `/menus/my` | 当前用户可见菜单树（按权限过滤启用项） | 登录 |
| GET | `/menus/{id}` | 菜单详情 | `menu:read` |
| POST | `/menus` | 创建目录/菜单/按钮 | `menu:create` |
| PATCH | `/menus/{id}` | 编辑菜单及调整上下级 | `menu:update` |
| DELETE | `/menus/{id}` | 删除非内置且无子节点的菜单 | `menu:delete` |
| GET | `/notifications` | 当前用户的通知分页列表（`is_read` 筛选） | 登录 |
| GET | `/notifications/unread-count` | 当前用户未读通知数 | 登录 |
| POST | `/notifications/read-all` | 当前用户全部通知标为已读 | 登录 |
| POST | `/notifications/{id}/read` | 通知标为已读（仅本人） | 登录 |
| DELETE | `/notifications/{id}` | 删除通知（仅本人） | 登录 |
| POST | `/notifications/send` | 发送通知给全部启用用户或指定用户，可选同时发邮件 | `notification:send` |
| POST | `/emails/send` | 向任意邮箱地址发送邮件（按收件人创建 `email.send` 任务，不创建站内通知） | `email:send` |
| GET | `/tasks` | 异步任务分页列表（status/task_type/keyword/时间范围） | `task:list` |
| GET | `/tasks/{id}` | 任务详情（payload/result/last_error） | `task:read` |
| POST | `/tasks/{id}/retry` | 重试失败任务 | `task:retry` |
| GET / PATCH | `/ops/config` | 查看脱敏运维配置 / 更新部署目标、GitHub 集成与 SMTP 配置（敏感值 write-only 加密存储） | `ops:read` / `ops:config` |
| POST | `/ops/config/sync-secrets` | 将部署与 SMTP/CORS 白名单配置同步到固定名称的 GitHub Actions Secrets | `ops:config` |
| GET | `/ops/pipeline/runs`、`/ops/pipeline/runs/{id}` | GitHub Actions 运行列表/详情（jobs & steps） | `ops:read` |
| POST | `/ops/pipeline/runs` | 触发白名单工作流（`ci-cd` 可选 deploy；`ops` 指定 test-connection/apply-env） | `ops:run` |
| POST | `/ops/pipeline/runs/{id}/rerun` | 重跑失败作业或整个运行 | `ops:run` |
| GET | `/ops/deployments` | 部署历史（同步 GitHub push/手动部署记录、分页） | `ops:read` |
| POST | `/ops/deployments/{id}/rollback` | 触发 `deploy-image.yml` 回滚到指定部署镜像（不降级数据库） | `ops:run` |

分页参数：`page`（默认 1）、`page_size`（默认 20，最大 100）；分页数据为 `{items, total, page, page_size}`。错误响应同样包含 `code`、`message`、`data`、`request_id`，并保留正确的 HTTP 状态码。

### 权限规则

- 权限码采用 `资源:操作` 形式，只表达后端能力；前端菜单与按钮由前端根据权限码自行决定。
- 超级管理员（`is_superuser=true`）跳过权限码检查。
- 非超级管理员不能分配超出自身权限范围的角色或权限，避免借授权提权；`user:update`、`role:update` 仍属于高信任权限，请谨慎授予。
- 只有超级管理员能操作超级管理员账号、授予超级管理员身份。
- 不能删除或停用当前登录账号；系统必须保留至少一个启用状态的超级管理员；内置 `super_admin` 角色不可删除、编码不可修改。

## 数据库与迁移

表结构变更一律通过 Alembic：

```bash
# 修改 app/models 后生成迁移并人工检查
alembic revision --autogenerate -m "add_xxx"
alembic upgrade head

# 回退一个版本
alembic downgrade -1
```

- 应用启动不会自动建表；部署时先执行 `alembic upgrade head`。
- 约束采用统一命名规范，迁移文件已纳入版本管理，请勿手改已执行的迁移。
- 种子脚本 `scripts/seed.py` 可重复执行：补齐权限项、保证内置角色存在且拥有全部权限。管理员已存在时不会重置其密码。
- 新增业务模块的推荐顺序：定义模型 → 生成迁移 → 写 schemas → repository → service（含权限与事务）→ 在 `api/v1` 添加路由并注册权限码 → 补测试。

## 菜单管理与动态路由

- **菜单模型**：`sys_menu` 通过 `parent_id` 自关联，`type` 区分 `dir`（目录，仅分组）、`menu`（页面，含路由路径与视图组件）、`button`（按钮，关联权限码）；`path` 唯一，`component` 为 `views/` 下相对路径（如 `users/UsersView`），`is_enabled` 控制是否启用，`is_visible` 控制侧边栏是否显示，`is_builtin` 保护种子菜单不可删除。
- **校验规则**：目录/菜单必须挂在根或目录下，按钮必须挂在菜单下并填写权限码；禁止父级成环；有子节点时不能修改类型；`permission_code` 必须存在于 `sys_permission`。
- **当前用户菜单**：`GET /api/v1/menus/my` 只返回启用节点，按用户权限码过滤（超管全部）；无权限的节点及其子树不返回，没有可见子节点的目录自动隐藏。
- **种子**：`scripts/seed.py` 幂等写入现有页面菜单（工作台、用户、组织架构、角色、文件、日志、系统配置、数据字典、菜单管理、个人中心）。
- **权限**：`menu:list/read/create/update/delete`（共 38 项）。

## 组织架构与数据权限

- **组织架构**：`sys_department` 通过 `parent_id` 自关联成树，支持启用状态、排序、负责人与联系电话；删除前校验是否存在下级部门或用户（409）；调整父级时禁止指向自己或后代。
- **用户归属部门**：`sys_user.dept_id` 可空外键（部门删除时 SET NULL），用户接口支持 `dept_id` 创建/修改/清空，`UserOut` 返回 `dept_id` 与 `department {id,name}`。
- **角色数据权限**：`sys_role.data_scope` 取值 `all`（全部）、`dept`（本部门）、`dept_and_children`（本部门及下级）、`self`（仅本人），创建默认 `self`，内置 `super_admin` 固定为 `all`；非超管不能设置超出自身范围的数据权限。
- **有效范围**：超管或任一角色为 `all` 则不受限；否则取所有角色中最宽的一项；`dept`/`dept_and_children` 在操作者无部门时退化为仅本人。
- **过滤位置**：`app/repositories/data_scope.py` 的 `DataScopeFilter` / `user_scope_conditions` 在 `UserRepository.list` 中统一注入条件（分页与 total 同时受控）；`app/services/data_scope.py` 提供范围解析、部门后代集合与 `can_access_user` 校验，用于详情、编辑、重置密码、删除、强制下线及创建/调整用户部门时的范围检查。
- 权限：`department:list/read/create/update/delete`（共 33 项）。

## 系统配置与数据字典

- **系统配置**：`sys_config` 保存键值配置，`value_type` 支持 `string/number/boolean/json`，service 按类型校验并规范化取值；`is_builtin` 配置由 `scripts/seed.py` 幂等写入（`site.name`、`site.description`），可修改值但不可删除；`is_public` 配置可通过 `GET /api/v1/configs/public` 提供给任意登录用户。
- **数据字典**：`sys_dict_type` 与 `sys_dict_item` 组成类型-字典项结构，同一类型内 `value` 唯一，删除类型通过外键级联清理字典项；`GET /api/v1/dicts/code/{code}` 只返回启用类型下的启用项（按 `sort`、`id` 排序），供前端下拉/标签渲染。
- 权限：`config:list/read/create/update/delete`、`dict:list/read/create/update/delete`（字典项操作复用 `dict:create/update/delete`），共 28 项权限。

## 审计日志

- **操作日志**：`app/core/audit.py` 的纯 ASGI 中间件记录 `/api/v1` 下写方法（POST/PUT/PATCH/DELETE），排除健康检查与登录/刷新接口；记录操作人（用户 ID + 用户名快照）、方法、路径、动作、资源、状态码、是否成功、耗时、IP、User-Agent、request_id 与脱敏后的请求摘要。
- **登录日志**：`AuthService.login` 在成功、用户不存在、密码错误、账号停用分支写入 `sys_login_log`；使用独立 Session 提交，失败请求回滚不会丢失日志，写入异常只记 warning 不影响登录结果。
- **脱敏**：`app/utils/masking.py` 递归替换键名包含 password/token/secret/authorization/cookie/credential 等字段的值为 `***`；非 JSON 请求体解析失败不保存原文，multipart 仅记录类型；摘要截断 500 字。
- **不可变快照**：日志表的 `user_id`/`username` 为写入时快照，不建外键，用户删除或改名后历史记录仍保留。
- 日志写入失败不会影响业务响应；操作日志表当前不做自动清理，生产环境可按需增加归档/保留策略。

## 文件上传与存储

- 存储后端通过 `app/storage` 抽象，当前实现为本地磁盘 `LocalStorage`，配置项：`STORAGE_BACKEND=local`、`UPLOAD_DIR`（默认 `backend/uploads`，相对路径按 backend 根目录解析）、`UPLOAD_MAX_SIZE_MB`（默认 10）、`UPLOAD_ALLOWED_EXTENSIONS`、`UPLOAD_INLINE_EXTENSIONS`（JSON 数组）。
- 存储 key 由服务端生成：`YYYY/MM/DD/<uuid>.<ext>`；原始文件名仅用于展示与下载头，会清理路径分隔符与控制字符。
- 服务端按扩展名推导 `content_type`，不信任客户端 `Content-Type`；默认 `Content-Disposition: attachment`，仅白名单图片与 PDF 允许 `inline=true` 预览；下载响应带 `X-Content-Type-Options: nosniff`。
- 不挂载公开静态目录，下载/预览均需 `file:read` 权限；前端通过带令牌的 Blob 请求获取内容。
- 一致性：上传先原子写盘再提交数据库，数据库失败时清理文件；删除先提交数据库再尽力删除物理文件，失败只记录日志；物理文件缺失时下载返回 410（`FILE_CONTENT_MISSING`）。
- 上传大小由 service 流式计数强制限制；Starlette 会先解析 multipart，因此生产环境需由 Nginx `client_max_body_size`（默认 12m）兜底，并保持 `UPLOAD_MAX_SIZE_MB` 与 Nginx 配置匹配。

## 测试与检查

```bash
pytest
ruff check .
ruff format --check .
```

测试自动从开发库名派生 `fask_admin_test`，使用独立连接并在每个用例前清空业务表，不会修改 `fask_admin` 的数据。请勿在测试中对开发库执行任何操作。

## 安全与部署说明

- 密码使用 Argon2 哈希；访问令牌默认 30 分钟，刷新令牌默认 7 天，类型严格区分。JWT 载荷包含 `ver`（用户 `token_version`），每次请求校验用户启用状态、版本号与 `jti` 黑名单：
  - 退出登录：当前 access 与（同用户的）refresh `jti` 写入 `sys_token_blacklist`；
  - 强制下线/重置密码/修改密码：递增 `token_version`，该用户所有已签发令牌立即失效；
  - 刷新令牌轮换：旧 refresh 使用后写入黑名单，重复使用判定为重放并递增 `token_version` 注销全部会话；
  - 密码复杂度：8-128 位、无空白、大写/小写/数字/特殊字符至少 3 类；管理员创建用户与重置密码后要求下次登录改密；密码超过 `PASSWORD_EXPIRE_DAYS`（默认 90 天，0 关闭）也会强制改密；
  - 登录保护：连续失败 `LOGIN_MAX_FAILURES`（默认 5）次锁定 `LOGIN_LOCK_MINUTES`（默认 15）分钟；失败达到 `LOGIN_CAPTCHA_AFTER_FAILURES`（默认 3）次后要求图形验证码；窗口内失败次数超过 `LOGIN_RATE_LIMIT_MAX`（默认 30）返回 429。
- 停用用户或刷新令牌时都会实时查询数据库，因此停用账号立即无法访问，旧 refresh token 也同步失效。
- 生产环境（`APP_ENV=production`）禁止 `DEBUG=true`、禁止 CORS 通配符 `*`，并要求 `JWT_SECRET_KEY` 为至少 32 位随机值。更换密钥会使全部已签发令牌失效。
- 日志中的 `request_id` 会透传到响应头 `X-Request-ID`；客户端可传入 1–64 位 `[A-Za-z0-9._-]` 的 ID 用于链路追踪，否则由服务端生成。
- 生产环境请使用最小权限的 MySQL 账号，而非 root，并通过部署平台注入 `.env` 中的敏感配置。
