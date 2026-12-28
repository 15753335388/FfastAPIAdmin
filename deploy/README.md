# 后端部署说明（Docker Compose + Nginx）

本目录用于把 `backend/` 部署到 Linux 服务器：

```text
浏览器 ──HTTP:80──▶ 主机 Nginx
                    ├── /、/assets/* 等 ──▶ 前端静态文件（/var/www/fastapi-admin）
                    └── /api/*、/docs 等 ──▶ 127.0.0.1:8000（api 容器） ──▶ mysql:3306（内部网络）
```

- `mysql`：MySQL 8.4，`utf8mb4`，数据保存在命名卷 `mysql_data`，不向主机或公网发布 3306 端口。
- `api`：由 `backend/Dockerfile` 构建（CD 使用 GHCR 镜像），仅发布到主机回环 `127.0.0.1:8000`，由 Nginx 对外提供 80 端口。
- 前端静态站点：`frontend/dist` 构建后发布到 `/var/www/fastapi-admin`，Nginx 提供 `index.html` history 回退并将 `/api/` 反代到 api 容器。
- `rabbitmq`：Celery 消息队列（内部网络，不发布端口），任务状态记录在 MySQL `sys_task`。
- `worker`：Celery worker（与 `api` 共用镜像）。
- `redis`：缓存与分布式支撑（AOF 持久化，密码来自 `REDIS_PASSWORD`，内部网络不发布端口）；Redis 不可用时应用会降级回退 MySQL/无缓存。
- 所有生产配置和密钥只存放在服务器上的 `deploy/.env.production`（权限 600），不提交、不打包上传本地 `.env`。

## 目录

```text
backend/Dockerfile
backend/.dockerignore
deploy/
├── docker-compose.yml
├── deploy_remote.sh
├── nginx/fastapi-admin.conf
├── env.production.example
└── README.md
```

## 首次部署

以下命令在服务器部署目录 `/opt/fastapi-admin/deploy` 执行，且服务器已安装 Docker Engine、Compose 插件与 Nginx。

### 1. 准备生产环境变量

```bash
cd /opt/fastapi-admin/deploy
cp env.production.example .env.production
chmod 600 .env.production
```

生成随机值并填写 `.env.production`：

```bash
openssl rand -hex 24   # 分别生成 MYSQL_ROOT_PASSWORD、MYSQL_PASSWORD
openssl rand -hex 48   # 生成 JWT_SECRET_KEY
openssl rand -hex 16   # 生成 SEED_ADMIN_PASSWORD
```

要点：

- `MYSQL_PASSWORD` 必须同时用于 `DATABASE_URL` 中 `fastapi_admin` 用户的密码。
- 当前数据库服务名是 `mysql`，因此 `DATABASE_URL` 的主机部分为 `mysql:3306`。
- `CORS_ORIGINS` 是 JSON 数组字符串，外层用单引号包裹，便于 Compose 读取。
- `APP_ENV=production` 时应用会拒绝 `DEBUG=true`、CORS 通配符 `*`、示例 JWT 密钥以及使用 `guest:guest` 的 `CELERY_BROKER_URL`。
- `SEED_ADMIN_PASSWORD` 仅用于首次初始化管理员；管理员创建后 seed 不会重置密码，可在首次登录改密后从文件中移除。
- `RABBITMQ_DEFAULT_USER/PASS` 同时用于 RabbitMQ 容器与 `CELERY_BROKER_URL`；`EMAIL_BACKEND=console` 时邮件只写日志，要真实发信改为 `smtp` 并填写 `SMTP_HOST`/`SMTP_FROM` 等。
- `REDIS_PASSWORD` 同时用于 Redis 容器启动参数与 `REDIS_URL`（`redis://:<密码>@redis:6379/0`）；`CONFIG_CACHE_TTL_SECONDS`/`DICT_CACHE_TTL_SECONDS` 控制配置与字典缓存时间。
- 所有 API/worker 容器共用同一份 `x-backend-env`（含 `REDIS_URL`），不要为部分实例单独关闭或改写 Redis 配置；`CACHE_DOUBLE_DELETE_DELAY_SECONDS=0.5`、`AUTH_BLACKLIST_NEGATIVE_CACHE_SECONDS=5` 控制缓存失效与黑名单负缓存窗口。

#### 邮件发送（SMTP）配置

默认 `EMAIL_BACKEND=console`：站内通知勾选「同时通过邮件发送」或「发送邮件」仍会生成 `email.send` 异步任务并由 worker 执行，但只在 API/worker 日志记录收件人与主题，不会真实投递。需要真实发信时在服务器 `.env.production` 中配置：

```dotenv
EMAIL_BACKEND=smtp
SMTP_HOST=smtp.example.com          # 邮件服务器地址
SMTP_PORT=587                       # 587=STARTTLS，465=隐式 TLS
SMTP_USERNAME=noreply@example.com   # 按邮件服务商要求填写，无认证可留空
SMTP_PASSWORD=替换为邮箱授权码或密码
SMTP_FROM=noreply@example.com       # 发件人地址（必填）
SMTP_FROM_NAME=FastAPI Admin        # 发件人显示名
SMTP_USE_TLS=false                  # 465 端口隐式 TLS 时设为 true
SMTP_START_TLS=true                 # 587 端口 STARTTLS 时设为 true；与 SMTP_USE_TLS 不能同时为 true
SMTP_TIMEOUT=15
```

要点：
- `EMAIL_BACKEND=smtp` 时启动会校验 `SMTP_HOST` 与 `SMTP_FROM` 非空；`SMTP_USE_TLS` 与 `SMTP_START_TLS` 不能同时开启。
- 修改 `.env.production` 后需要重建容器使环境变量生效：`docker compose --env-file .env.production up -d api worker`。
- 验证：登录后进入「消息通知」→ 使用「发送邮件」填写收件人/主题/正文，或在「发送通知」勾选同时发邮件；到「任务管理」查看 `email.send` 任务状态与 `result`/`last_error`，并用 `docker compose logs api worker` 辅助排查。SMTP 连接/认证失败时任务会按 `CELERY_TASK_MAX_ATTEMPTS` 重试后标记 `failed`，可在任务管理页重试。
- 密码等敏感值只放在服务器 `.env.production`（权限 600），不要提交到仓库或输出到日志。

### 2. 构建并启动数据库

```bash
docker compose --env-file .env.production config --quiet
docker compose --env-file .env.production build
docker compose --env-file .env.production up -d mysql
docker compose --env-file .env.production ps
```

等待 `mysql` 状态变为 `healthy`。

### 3. 迁移与初始化数据

```bash
docker compose --env-file .env.production run --rm api alembic upgrade head
docker compose --env-file .env.production run --rm api python scripts/seed.py
```

再次执行 seed 应提示超级管理员已存在，用于确认幂等。

### 4. 启动 API、RabbitMQ 与 Celery worker

```bash
docker compose --env-file .env.production up -d rabbitmq redis api worker
docker compose --env-file .env.production ps
docker compose --env-file .env.production logs --tail=100 api worker
```

`worker` 与 `api` 使用同一镜像，执行 `celery -A app.worker.celery_app:celery_app worker`；任务状态记录在 MySQL `sys_task` 表，可在后台「任务管理」页查看与重试。

### 5. 配置 Nginx

```bash
install -m 644 nginx/fastapi-admin.conf /etc/nginx/conf.d/fastapi-admin.conf
nginx -t && systemctl reload nginx
```

Nginx 将静态前端目录 `/var/www/fastapi-admin` 作为站点根目录（history 路由回退到 `index.html`），并将 `/api/*`、`/docs`、`/redoc`、`/openapi.json` 代理到 `127.0.0.1:8000`；同时移除 `/etc/nginx/sites-enabled/default` 以免默认欢迎页占用 80 端口。首次手动部署时需先将 `frontend/dist` 内容放到 `/var/www/fastapi-admin`（CI/CD 部署会自动上传并解压）。

若启用了主机防火墙，只需放行 SSH 与 80；**不要**放行 8000 与 3306。云服务器还需在安全组中放行 TCP 80。

## 当前部署实例

- 服务器：`8.146.233.132`（Ubuntu 24.04，Docker + Compose，主机 Nginx）
- 部署目录：`/opt/fastapi-admin/`；后端源码 `backend/`，部署文件 `deploy/`
- 数据库与配置：`deploy/.env.production`（`600`，包含生成的 MySQL、JWT 与初始管理员密码，不在仓库中）
- Nginx 站点配置：`/etc/nginx/conf.d/fastapi-admin.conf`
- Compose 项目名：`fastapi-admin`；容器：`fastapi-admin-api-1`、`fastapi-admin-mysql-1`、`fastapi-admin-rabbitmq-1`、`fastapi-admin-redis-1`、`fastapi-admin-worker-1`

查看初始管理员密码（仅服务器 root 可读）：

```bash
grep '^SEED_ADMIN_PASSWORD=' /opt/fastapi-admin/deploy/.env.production
```

> 云服务器需在控制台安全组/防火墙中放行 TCP 80；主机侧 `ufw` 与 `iptables` 未拦截，8000 与 3306 只分别绑定回环和容器内部网络。

## 日常运维

```bash
cd /opt/fastapi-admin/deploy

# 查看状态与日志
docker compose --env-file .env.production ps
docker compose --env-file .env.production logs -f --tail=200 api

# 重启
docker compose --env-file .env.production restart api

# 更新后端代码后：重新构建并滚动启动（worker 与 api 共用镜像）
docker compose --env-file .env.production build api
docker compose --env-file .env.production run --rm api alembic upgrade head
docker compose --env-file .env.production up -d api worker

# 查看 Celery worker 日志
docker compose --env-file .env.production logs -f --tail=200 worker
```

### 数据库备份与恢复

```bash
# 备份（把 <root-password> 换成 MYSQL_ROOT_PASSWORD，避免写入历史可改为交互输入）
docker compose --env-file .env.production exec -T mysql \
  sh -c 'exec mysqldump -uroot -p"$MYSQL_ROOT_PASSWORD" --single-transaction --routines --triggers "$MYSQL_DATABASE"' \
  > backup_$(date +%F_%H%M).sql

# 恢复
docker compose --env-file .env.production exec -T mysql \
  sh -c 'exec mysql -uroot -p"$MYSQL_ROOT_PASSWORD" "$MYSQL_DATABASE"' < backup_xxx.sql
```

备份文件包含业务数据，请限制访问权限并妥善保存。文件上传内容保存在 `uploads_data` 卷中（容器内 `/srv/app/uploads`），需与 MySQL 一起纳入备份；Nginx `client_max_body_size` 需不小于 `UPLOAD_MAX_SIZE_MB + 2m`，且不要配置 `/uploads/` 静态目录以免绕过鉴权。

## GitHub Actions CI/CD

仓库内置 `.github/workflows/ci-cd.yml`：

- **CI（所有 push / pull_request）**：
  - 后端：MySQL 8.4 + Redis 7 service 容器，执行 `ruff check`、`ruff format --check`、`alembic upgrade head` + `alembic check`、`pytest`；
  - 前端：Node 22 + pnpm 10，执行 `pnpm install --frozen-lockfile`、`type-check`、`lint`、`format:check`、`test`、`build`，并上传 `frontend/dist` 为 artifact（保留 7 天）；部署作业会下载该 artifact、打包上传到服务器并在 `deploy_remote.sh` 中发布到 `/var/www/fastapi-admin`；
  - 镜像：构建 `backend/Dockerfile`（PR 与非 main 分支仅构建验证，不推送）。
- **CD（push 到 `main`，或手动触发 `workflow_dispatch` 并勾选 `deploy`）**：
  - 推送镜像到 GHCR：`ghcr.io/<小写 owner>/fastapi-admin-api:sha-<commit前12位>` 与 `:latest`；
  - 通过 SSH 登录服务器：备份并上传最新 `deploy/docker-compose.yml`、`deploy/deploy_remote.sh`、`deploy/nginx/fastapi-admin.conf` 与前端构建包 `frontend-dist.tar.gz`；`deploy_remote.sh` 解压前端到 `/var/www/fastapi-admin`、同步 Nginx 配置并 `nginx -t && systemctl reload nginx`，再用 `GITHUB_TOKEN` 登录 GHCR 拉取镜像，执行 `alembic upgrade head` 与幂等 `seed.py`，重启 `api` / `worker`，轮询 `http://127.0.0.1:8000/api/v1/health` 完成健康检查；
  - `deploy` 作业使用 `production` Environment 且串行执行（`deploy-production` 并发组，不取消进行中的部署）。

在 GitHub 仓库 **Settings → Secrets and variables → Actions** 配置（建议放在 `production` Environment 下）：

| Secret | 必填 | 说明 |
| --- | --- | --- |
| `DEPLOY_HOST` | 是 | 服务器地址（如 `8.146.233.132`） |
| `DEPLOY_USER` | 是 | 部署 SSH 用户（需能执行 docker compose 与写入 `/opt/fastapi-admin/deploy`） |
| `DEPLOY_AUTH_METHOD` | 否 | 认证方式 `key`（默认）或 `password`；由运维发布中心同步时自动写入 |
| `DEPLOY_SSH_KEY` | key 认证必填 | 部署私钥（对应服务器 `~/.ssh/authorized_keys`；可由运维发布中心生成/同步） |
| `DEPLOY_SSH_PASSWORD` | password 认证必填 | 服务器登录密码（runner 通过 `sshpass` + `SSHPASS` 环境变量使用，不出现在命令行） |
| `DEPLOY_PORT` | 否 | SSH 端口，默认 22 |

- GHCR 镜像推送/拉取使用 Actions 内置 `GITHUB_TOKEN`（workflow 已声明 `packages: write` / `packages: read`），无需额外密码；首次推送后可在 GitHub Packages 中确认包权限允许仓库 Actions 访问。
- 未配置 `DEPLOY_HOST` / `DEPLOY_USER` / `DEPLOY_SSH_KEY` 时，部署作业输出 warning 并跳过服务器操作（流水线保持绿色），CI 与镜像构建仍正常执行。
- 服务器前置条件：`/opt/fastapi-admin/deploy/.env.production` 已包含 `DATABASE_URL`、`JWT_SECRET_KEY`、`CELERY_BROKER_URL`、`REDIS_URL` 等变量（workflow 不会覆盖服务器密钥文件，缺失时部署步骤报错退出）；服务器可访问 `ghcr.io`。
- 手动触发：Actions → CI/CD → Run workflow，勾选 `deploy` 可按当前分支提交推送镜像并部署。
- 回滚：在服务器 `/opt/fastapi-admin/deploy` 使用旧镜像标签执行
  `API_IMAGE=ghcr.io/<owner>/fastapi-admin-api:<旧tag> docker compose --env-file .env.production up -d api worker`
  （镜像需仍在 GHCR 中；`docker-compose.yml.bak` 为上一次部署前的 compose 备份）。
- 本地等价验证命令：后端 `ruff check . && ruff format --check . && alembic check && pytest -q`；前端 `pnpm type-check && pnpm lint && pnpm format:check && pnpm test && pnpm build`。

## 前端「运维发布」中心（/ops）

管理后台新增「运维发布」页（权限 `ops:read` 查看、`ops:config` 保存/同步、`ops:run` 触发），把原先分散在 GitHub Secrets、服务器 `.env.production` 与人工文档里的配置统一到界面管理，但仍以 GitHub Actions 作为执行引擎：

- **流水线页签**：查看 `ci-cd.yml` 与 `ops.yml` 的运行记录、作业与步骤状态、跳转 GitHub 日志；支持按分支/状态筛选、手动触发 CI/CD（可勾选 deploy）、重跑失败作业或整个运行。
- **部署与服务器页签**：维护 GitHub 集成（owner/repo/workflow/branch/Token）、部署目标（host/port/user、`key`/`password` 认证与凭据、部署目录、前端目录、公网地址）、SMTP 配置与 `CORS_ORIGINS`；敏感值只写不读（接口仅返回 `has_*` 标记，不回显明文）。
- **受控操作**：
  - 「保存配置」：使用 `OPS_SECRET_KEY`（Fernet）加密写入 MySQL `sys_ops_config`；
  - 「同步到 GitHub Secrets」：调用 GitHub API 把部署目标/凭据与白名单 SMTP/CORS 配置写入固定名称的仓库 Secrets（`DEPLOY_HOST`、`DEPLOY_PORT`、`DEPLOY_USER`、`DEPLOY_AUTH_METHOD`、`DEPLOY_SSH_KEY`、`DEPLOY_SSH_PASSWORD`、`EMAIL_BACKEND`、`SMTP_*`、`CORS_ORIGINS`）；
  - 「测试服务器连接」/「应用服务器配置」：触发 `.github/workflows/ops.yml` 的 `test-connection` / `apply-env`；服务器端 `deploy/ops_remote.sh` 只读检查环境，或从 stdin 读取白名单键更新 `.env.production`（备份为 `.production.bak`、`chmod 600`、`docker compose config` 校验、重启 api/worker、健康检查），不提供任意命令执行；
  - 「立即部署」：触发 `ci-cd.yml`（`deploy=true`）。
- **前置配置**：
  - 服务器 `/opt/fastapi-admin/deploy/.env.production` 需要 `OPS_SECRET_KEY`（生成：`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`，与 compose 环境变量一起传入 api/worker；密钥变更后已保存密文需重新填写）；
  - 界面填写 GitHub 仓库与 fine-grained PAT（需要该仓库 Actions 读写、Secrets 读写、Metadata 读权限）；PAT 仅加密保存在 MySQL，由后端代理调用 GitHub API（服务器已确认可访问 `api.github.com`）；
  - 认证方式建议 `SSH 密钥`：保存私钥后界面会展示派生公钥，将其加入服务器 `/root/.ssh/authorized_keys`；若改用 `SSH 密码`，`DEPLOY_SSH_PASSWORD` 会同步为 GitHub Secret，`ops.yml` / `ci-cd.yml` 在 runner 上安装 `sshpass` 并通过 `SSHPASS` 环境变量完成 SSH/SCP；
  - 服务器地址、端口、用户或密码变化时：在界面修改并「保存配置」→「同步到 GitHub Secrets」→「测试服务器连接」→「立即部署」即可，无需手工改多条配置。
- 所有修改/同步/触发操作记录到操作日志（摘要自动脱敏 `password/token/secret/private_key/ssh_key`）；未配置 `OPS_SECRET_KEY` 时拒绝保存敏感字段。

### 部署历史与回滚

- 「运维发布 → 部署历史」展示 `sys_deploy_record` 记录：手动触发的部署/回滚、从 GitHub 同步的 `main` 分支 push 成功部署（`image_tag=sha-<head_sha 前 12 位>`）以及通过 GitHub 页面手动触发且部署作业成功的运行；页面刷新时后端会调用 GitHub API 更新未完成记录的状态。
- 回滚操作会触发 `.github/workflows/deploy-image.yml`（输入目标 `image_tag`）：通过 SSH 拉取指定历史镜像并重启 api/worker；**跳过数据库迁移与 seed，不会降级或恢复数据库结构**，执行前需确认旧版本代码兼容当前数据库。
- 前端静态快照：正常部署时 `deploy_remote.sh` 会把本次前端构建包保存为服务器 `/opt/fastapi-admin/deploy/releases/frontend-<tag>.tar.gz`（最多保留最近 10 份）；回滚时若存在同 tag 快照则原子恢复前端静态文件，否则保留当前前端并输出警告。该功能上线前发布的历史部署没有前端快照，仅能回滚后端镜像。
- 回滚记录与原部署关联（`source_record_id`），状态同样随 GitHub 运行同步更新；回滚与部署共用 `deploy-production` 并发组，串行执行。

## 安全与回滚

- 不要执行 `docker compose down -v`，`-v` 会删除 MySQL、RabbitMQ 等数据卷。
- 应用发布失败时保留卷和数据，回退代码后重新 `build`、`up -d api`。
- Nginx 配置先执行 `nginx -t`；校验失败时不要 reload，直接修复或删除本项目新增的配置文件。
- 仓库中的 `env.production.example` 只含占位符，服务器上的 `.env.production` 权限保持 600。
- 当前按 IP + HTTP 方式提供服务；后续绑定域名后应配置 HTTPS（如 Certbot）并把 CORS 收紧到正式前端域名。
