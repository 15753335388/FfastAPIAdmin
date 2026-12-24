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
```

- Swagger：<http://127.0.0.1:8000/docs>
- 健康检查：<http://127.0.0.1:8000/api/v1/health>
- PyCharm 可直接运行 `backend/main.py`（内部导出 `app.main:app`），并将解释器指向 conda `py3.11`、工作目录设为 `backend/`。

首次运行前从 `.env.example` 复制并按需修改配置。数据库密码中的 `@ : / # %` 等字符需要 URL 编码；`CORS_ORIGINS` 使用 JSON 数组格式。

## 目录结构

```text
backend/
├── app/
│   ├── main.py              # 应用工厂：装配日志、中间件、异常处理、路由与 lifespan
│   ├── core/                # 基础设施：配置、JWT/密码哈希、异常与错误码、日志、request_id、权限码
│   ├── db/                  # Declarative Base、异步引擎与 Session、幂等建库
│   ├── models/              # ORM：用户、角色、权限及两张关联表
│   ├── schemas/             # Pydantic 请求/响应模型与边界校验
│   ├── repositories/        # 查询构造、分页过滤、显式预加载；不提交事务
│   ├── services/            # 业务规则、数据级鉴权、事务边界；失败抛 AppError
│   ├── api/
│   │   ├── deps.py          # 数据库会话、当前用户、权限、分页和 service 依赖
│   │   ├── responses.py     # 成功响应包装
│   │   └── v1/              # health / auth / users / roles / permissions 路由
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
| POST | `/auth/login` | 账号密码登录 | 无 |
| POST | `/auth/refresh` | 用 refresh token 换取新令牌 | 无 |
| GET | `/auth/me` | 当前用户信息与权限码 | 登录 |
| GET | `/users` | 用户分页列表，支持 `keyword`、`is_active` | `user:list` |
| GET | `/users/{id}` | 用户详情 | `user:read` |
| POST | `/users` | 创建用户并分配角色 | `user:create` |
| PATCH | `/users/{id}` | 编辑资料、角色、启用状态 | `user:update` |
| POST | `/users/{id}/reset-password` | 重置密码 | `user:reset_password` |
| DELETE | `/users/{id}` | 删除用户 | `user:delete` |
| GET | `/roles` | 角色分页列表，支持 `keyword` | `role:list` |
| GET | `/roles/{id}` | 角色详情（含权限） | `role:read` |
| POST | `/roles` | 创建角色并分配权限 | `role:create` |
| PATCH | `/roles/{id}` | 编辑角色及权限 | `role:update` |
| DELETE | `/roles/{id}` | 删除角色 | `role:delete` |
| GET | `/permissions` | 全部权限项 | `permission:list` |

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

## 测试与检查

```bash
pytest
ruff check .
ruff format --check .
```

测试自动从开发库名派生 `fask_admin_test`，使用独立连接并在每个用例前清空业务表，不会修改 `fask_admin` 的数据。请勿在测试中对开发库执行任何操作。

## 安全与部署说明

- 密码使用 Argon2 哈希；访问令牌默认 30 分钟，刷新令牌默认 7 天，类型严格区分。令牌为无状态 JWT，**修改密码或退出登录不会使已签发的 access token 立即失效**（最长保留 30 分钟）；如需强制下线，可缩短有效期或后续引入令牌黑名单/版本号。
- 停用用户或刷新令牌时都会实时查询数据库，因此停用账号立即无法访问，旧 refresh token 也同步失效。
- 生产环境（`APP_ENV=production`）禁止 `DEBUG=true`、禁止 CORS 通配符 `*`，并要求 `JWT_SECRET_KEY` 为至少 32 位随机值。更换密钥会使全部已签发令牌失效。
- 日志中的 `request_id` 会透传到响应头 `X-Request-ID`；客户端可传入 1–64 位 `[A-Za-z0-9._-]` 的 ID 用于链路追踪，否则由服务端生成。
- 生产环境请使用最小权限的 MySQL 账号，而非 root，并通过部署平台注入 `.env` 中的敏感配置。
