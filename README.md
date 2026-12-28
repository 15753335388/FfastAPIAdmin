# FastAPI Admin 全栈管理后台

前后端分离的管理后台基础环境：

- **backend/**：FastAPI + Pydantic v2 + SQLAlchemy 2（异步）+ MySQL，内置 JWT 双令牌、RBAC、Alembic、统一响应/异常和接口测试。
- **frontend/**：Vue 3 + TypeScript + Vite + Element Plus + Pinia，包含登录、后台布局、用户管理、角色管理、组织架构、菜单管理、文件管理、日志管理、系统配置、数据字典、个人中心和 403/404，直接对接后端 `/api/v1`。

## 目录结构

```text
faskAPIAdmin/
├── backend/                     # FastAPI 服务
│   ├── app/                     # 按 core / db / models / schemas / repositories / services / api 分层
│   ├── alembic/                 # 数据库迁移
│   ├── scripts/                 # 幂等建库、初始化权限/角色/管理员
│   ├── tests/                   # 仅连接独立 *_test 库的集成测试
│   ├── docs/project-structure.md
│   ├── alembic.ini  pyproject.toml  main.py
│   ├── .env  .env.example        # 后端配置（.env 不提交）
│   └── README.md
├── frontend/                    # Vue 3 管理后台
│   ├── src/
│   │   ├── api/                 # Axios 客户端、令牌刷新与各资源接口
│   │   ├── types/               # 与后端响应模型对齐的 TypeScript 类型
│   │   ├── stores/              # Pinia 会话与权限状态
│   │   ├── router/              # 路由与登录/权限守卫
│   │   ├── layouts/             # 后台整体布局
│   │   ├── views/               # 登录、工作台、用户、角色、组织架构、菜单、文件、日志、配置、字典、个人中心、错误页
│   │   ├── components/          # 侧边栏、页头、表单对话框、错误状态
│   │   ├── utils/               # 令牌存储、权限判断、UTC 时间格式化
│   │   └── styles/              # 主题与全局样式
│   ├── tests/                   # Vitest 单元测试
│   ├── .env.example  vite.config.ts  package.json  pnpm-lock.yaml
│   └── README.md
├── .gitignore
└── README.md
```

## 快速开始

需要本机 MySQL 8+/9+、Python 3.11（conda 环境 `py3.11`）、Node.js 20.19+（当前使用 Node 24）与 pnpm 10。

### 1. 启动后端

```bash
cd backend

# 安装依赖（含开发依赖）
python -m pip install -e ".[dev]"

# 首次使用：创建数据库、执行迁移、初始化管理员
python scripts/create_database.py
alembic upgrade head
python scripts/seed.py

# 启动服务
uvicorn app.main:app --reload

# 另开终端启动 Celery worker（需本机 RabbitMQ 服务运行中；Windows 需 --pool=solo）
python -m celery -A app.worker.celery_app:celery_app worker --loglevel=INFO --pool=solo
```

- API 地址：<http://127.0.0.1:8000/api/v1>
- Swagger：<http://127.0.0.1:8000/docs>
- 初始管理员：`admin`，初始密码见 `backend/.env` 中的 `SEED_ADMIN_PASSWORD`（首次登录后建议修改）
- 异步任务依赖 RabbitMQ（默认 `amqp://guest:guest@127.0.0.1:5672//`）；本机没有 RabbitMQ 时可在 `backend/.env` 设置 `CELERY_TASK_ALWAYS_EAGER=true` 让任务在 API 进程内执行
- 根目录 `start.bat` / `stop.bat` 可一键启动/停止后端、前端与 Celery worker（Windows 使用 `--pool=solo`，worker 需先启动本机 RabbitMQ 服务）

后端配置位于 `backend/.env`，可从 `backend/.env.example` 创建。数据库、迁移与安全说明见 [backend/README.md](backend/README.md)。

### 2. 启动前端

另开一个终端：

```bash
cd frontend
pnpm install
pnpm dev
```

- 管理后台：<http://127.0.0.1:5173>
- 开发环境默认由 `frontend/.env.development` 指定远程后端 `http://8.146.233.132/api/v1`
- 需要改为本地后端时，在该文件中注释远程地址并启用 `# VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1`；远程与本地地址均已保留注释
- 权限与页面说明见 [frontend/README.md](frontend/README.md)

## 常用命令

| 位置 | 命令 | 说明 |
| --- | --- | --- |
| `backend/` | `pytest` | 使用 `fask_admin_test` 运行集成测试 |
| `backend/` | `ruff check .` / `ruff format --check .` | 代码检查与格式检查 |
| `backend/` | `alembic revision --autogenerate -m "..."` | 修改模型后生成迁移 |
| `frontend/` | `pnpm type-check` | Vue/TypeScript 类型检查 |
| `frontend/` | `pnpm lint` / `pnpm format:check` | ESLint 与 Prettier 检查 |
| `frontend/` | `pnpm test` | Vitest 单元测试 |
| `frontend/` | `pnpm build` | 类型检查并生成生产构建到 `dist/` |

## 前后端约定

- 后端统一响应为 `{code, message, data, request_id}`；前端请求层负责解包 `data` 并把业务错误转换为提示。
- 访问令牌由前端随请求头 `Authorization: Bearer ...` 发送；遇到 401 时使用 refresh token 单飞刷新并重试一次，刷新失败清理会话并回到登录页。
- 前端路由和按钮按权限码显示，超级管理员不受限制。完整使用用户管理还需 `role:list`（加载角色选项），完整使用角色管理还需 `permission:list`（加载权限选项）；内置超级管理员默认拥有全部 45 项权限。
- 后端时间字段为 UTC 不带时区的 ISO 字符串，前端展示前会按 UTC 解析再转换为本地时间。

## 持续集成与部署

仓库包含 GitHub Actions 流水线 `.github/workflows/ci-cd.yml`：push / PR 自动执行后端测试与检查（MySQL + Redis service 容器）、前端类型检查/测试/构建与后端镜像构建；push 到 `main` 或手动触发 `deploy` 时推送镜像到 GHCR，并通过 SSH 自动部署到服务器（需配置 `DEPLOY_HOST`、`DEPLOY_USER`、`DEPLOY_SSH_KEY`，详见 [deploy/README.md](deploy/README.md)）。

## 文档

- [backend/README.md](backend/README.md)：后端启动、接口清单、迁移、测试与安全说明
- [backend/docs/project-structure.md](backend/docs/project-structure.md)：后端分层职责、请求流转、鉴权边界与修改指南
- [frontend/README.md](frontend/README.md)：前端结构、脚本、权限控制、请求刷新机制与部署说明
- [deploy/README.md](deploy/README.md)：后端 Docker Compose + Nginx 部署、更新、备份与回滚说明
- [编程日志.md](编程日志.md)：项目从搭建、前端开发到远程部署与问题排查的完整过程记录

## 生产部署要点

- 后端通过环境变量注入 `APP_ENV=production`、数据库连接、强随机 `JWT_SECRET_KEY` 和允许的前端来源；启动前执行 `alembic upgrade head`。
- 前端执行 `pnpm build` 后由 CI/CD 发布到服务器 `/var/www/fastapi-admin`，Nginx 静态托管并反代 `/api` 到后端；路由使用 history 模式，已配置回退到 `index.html`。
- 不要提交任何 `.env` 文件。生产环境应使用最小权限的 MySQL 账号。
