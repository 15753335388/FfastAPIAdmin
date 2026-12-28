# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概览

前后端分离管理后台：`backend/`（FastAPI + Pydantic v2 + SQLAlchemy 2 异步 + MySQL）与 `frontend/`（Vue 3 + TypeScript + Vite + Element Plus + Pinia）。更完整的逐文件说明见 `backend/docs/project-structure.md`、`backend/README.md`、`frontend/README.md`、`deploy/README.md`。

## 常用命令

### 后端（在 `backend/` 执行，conda 环境 `py3.11`）

```bash
python -m pip install -e ".[dev]"     # 安装含开发依赖
python scripts/create_database.py     # 幂等创建开发库 fask_admin 与测试库 fask_admin_test
alembic upgrade head                  # 建表/升级（启动不会自动建表）
python scripts/seed.py                # 幂等写入权限、内置角色、首个超级管理员
uvicorn app.main:app --reload         # 开发服务（:8000，Swagger /docs）
python -m celery -A app.worker.celery_app:celery_app worker --loglevel=INFO --pool=solo  # Celery worker（需本机 RabbitMQ；Windows 用 --pool=solo；无 RabbitMQ 可设 CELERY_TASK_ALWAYS_EAGER=true）

pytest                                # 集成测试，连接独立 fask_admin_test 库
pytest tests/test_user_flow.py::test_name      # 单个用例
ruff check . && ruff format --check .
alembic revision --autogenerate -m "..."       # 改模型后生成迁移，需人工审查
alembic downgrade -1
```

测试需要本地 MySQL 运行；`tests/conftest.py` 在导入应用前把 `DATABASE_URL` 切到派生测试库，每用例前重建表/清空数据。禁止绕过 fixture 对开发库写操作。

### 前端（在 `frontend/` 执行，pnpm 10 / Node 20.19+）

```bash
pnpm install
pnpm dev                              # :5173
pnpm test                             # Vitest（jsdom）
pnpm vitest run tests/permission.spec.ts       # 单个测试文件
pnpm type-check                       # vue-tsc -b
pnpm lint
pnpm format:check
pnpm build                            # vue-tsc -b && vite build -> dist/
```

开发环境后端地址由 `frontend/.env.development` 的 `VITE_API_BASE_URL` 决定，默认指向远程 `http://8.146.233.132/api/v1`；本地联调时通过注释切换为 `http://127.0.0.1:8000/api/v1` 或 `/api/v1`（走 `vite.config.ts` 中的 `/api` 代理）。

## 后端架构要点

调用链：`api/router → services → repositories → models/db`，`schemas` 定义边界形状，`core`/`utils` 不依赖业务。

- **路由**（`app/api/v1/*`）：只做参数绑定、`require_permissions(Perm.XXX)` 依赖声明、调用 service 并用 `success(data, request)` 包装；不写业务规则、不直接查库。
- **service**：业务规则、数据/授权范围校验（`ensure_permissions_cover` 防止授出自己没有的权限）、超管与内置角色保护、事务边界。通过 `commit_or_conflict` 提交并把 `IntegrityError` 转 409；失败抛 `AppError(code, message, status_code=...)`，不构造 HTTP 响应。service 通过 `app/api/deps.py` 的 `Depends` 工厂按请求注入 session。
- **repository**：只组织 `select/delete`、分页过滤与 `selectinload` 预加载，不提交事务。所有 ORM 关系为 `lazy="raise"`，访问新的关系必须显式 `selectinload`。删除用户/角色用 Core `DELETE`，靠外键 `ON DELETE CASCADE` 清理关联表。
- **鉴权**：路由依赖回答功能入口权限码（`资源:操作`，定义在 `app/core/permissions.py` 的 `Perm` 与 `PERMISSION_DEFINITIONS`）；数据级规则在 service。超管 `is_superuser=true` 跳过权限码。`get_current_user` 每次请求实时查库加载用户、角色与权限；JWT 分 access/refresh 类型，Argon2 哈希密码。
- **响应与异常**：统一信封 `{code, message, data, request_id}`（成功 `code=0`，错误码登记在 `core/exceptions.py` 的 `ErrorCode`）；`RequestContextMiddleware` 透传/生成 `X-Request-ID` 并写入日志 ContextVar。分页 `{items, total, page, page_size}`，`page_size` 上限 100。
- **时间**：数据库 `DATETIME` 存 UTC 朴素时间，用 `utils/time.py::utcnow()` 生成，不在业务代码混用本地时间。
- **新增模块顺序**：model → `alembic revision --autogenerate` → schema → repository → service → `api/v1` 路由 → `api/v1/__init__.py` 注册 → 测试；新增权限项需在 `core/permissions.py` 登记并重跑 `scripts/seed.py`。
- **生产安全校验**：`APP_ENV=production` 时 `validate_security_settings` 拒绝 `DEBUG=true`、CORS `*`、示例 `JWT_SECRET_KEY` 与默认 guest broker；Redis 不可用时自动降级回退 MySQL/跳过缓存/无锁（`REDIS_URL` 留空即关闭 Redis 增强）。

## 前端架构要点

- **请求层**（`src/api/client.ts`）：Axios 实例负责解包 `{code, message, data, request_id}`；错误归一化为 `ApiError`（优先后端 `message`，422 取第一条字段错误）。401（登录/刷新接口除外）用 `refreshClient` 单飞刷新（并发 401 共用同一 Promise），成功后只重试原请求一次，失败清理令牌并跳转 `/login?redirect=...`。
- **会话**（`src/stores/auth.ts`、`src/utils/auth-storage.ts`）：access/refresh token 存 `localStorage`；`/auth/me` 返回当前用户与权限码。路由守卫（`src/router/index.ts`）在刷新页面时若无用户信息会调用 `fetchMe()` 恢复；路由 `meta.permission` 控制页面访问，按钮/菜单由 `hasPermission()` 按权限码判断，超管不受限。修改当前用户资料或其角色权限后需重新 `fetchMe()`。
- **权限联动**：用户表单角色选项依赖 `role:list`，角色表单权限选项依赖 `permission:list`，缺权限时页面需提示并保持已有绑定不被清空。
- **时间展示**：后端返回不带时区的 UTC ISO 字符串，`src/utils/datetime.ts` 补 `Z` 后按本地时区格式化。
- **类型与后端对齐**：`src/types/` 与后端 schemas 对应；改动响应字段时同步修改两端。
- **构建部署**：路由为 history 模式，Nginx 需回退到 `index.html` 并把 `/api` 反代到后端；生产配置与密钥只放在服务器 `deploy/.env.production`，不提交任何 `.env`。

## CI/CD

`.github/workflows/ci-cd.yml`（GitHub Actions）：后端测试与检查使用 MySQL 8.4 + Redis 7 service、前端 Node 22 + pnpm 10；push `main` / 手动 `deploy` 时推送 GHCR 镜像并通过 SSH 执行 `deploy/deploy_remote.sh` 部署 api/worker。修改 workflow 或部署脚本后需保证与本地等价命令一致：后端 `ruff check . && ruff format --check . && alembic check && pytest -q`，前端 `pnpm type-check && pnpm lint && pnpm format:check && pnpm test && pnpm build`。

## 仓库约定

- `backend/.env`、`deploy/.env.production` 等本地/生产配置不入库；模板为 `backend/.env.example`、`deploy/env.production.example`。
- 已执行的 Alembic 迁移不要手改；`alembic.ini` 保持 ASCII。
- 注释约定：模块/类/方法 docstring 说明职责、边界与副作用；行内注释只解释“为什么”。
