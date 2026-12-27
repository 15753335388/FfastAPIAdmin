# 后端部署说明（Docker Compose + Nginx）

本目录用于把 `backend/` 部署到 Linux 服务器：

```text
浏览器 ──HTTP:80──▶ 主机 Nginx ──▶ 127.0.0.1:8000（api 容器） ──▶ mysql:3306（内部网络）
```

- `mysql`：MySQL 8.4，`utf8mb4`，数据保存在命名卷 `mysql_data`，不向主机或公网发布 3306 端口。
- `api`：由 `backend/Dockerfile` 构建，仅发布到主机回环 `127.0.0.1:8000`，由 Nginx 对外提供 80 端口。
- 所有生产配置和密钥只存放在服务器上的 `deploy/.env.production`（权限 600），不提交、不打包上传本地 `.env`。

## 目录

```text
backend/Dockerfile
backend/.dockerignore
deploy/
├── docker-compose.yml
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
- `APP_ENV=production` 时应用会拒绝 `DEBUG=true`、CORS 通配符 `*` 和示例 JWT 密钥。
- `SEED_ADMIN_PASSWORD` 仅用于首次初始化管理员；管理员创建后 seed 不会重置密码，可在首次登录改密后从文件中移除。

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

### 4. 启动 API

```bash
docker compose --env-file .env.production up -d api
docker compose --env-file .env.production ps
docker compose --env-file .env.production logs --tail=100 api
```

### 5. 配置 Nginx

```bash
install -m 644 nginx/fastapi-admin.conf /etc/nginx/conf.d/fastapi-admin.conf
nginx -t && systemctl reload nginx
```

Nginx 将 80 端口的全部路径代理到 `127.0.0.1:8000`，因此 `/api/v1/*`、`/docs`、`/openapi.json` 均可用。

若启用了主机防火墙，只需放行 SSH 与 80；**不要**放行 8000 与 3306。云服务器还需在安全组中放行 TCP 80。

## 当前部署实例

- 服务器：`8.146.236.233`（Ubuntu 24.04，Docker + Compose，主机 Nginx）
- 部署目录：`/opt/fastapi-admin/`；后端源码 `backend/`，部署文件 `deploy/`
- 数据库与配置：`deploy/.env.production`（`600`，包含生成的 MySQL、JWT 与初始管理员密码，不在仓库中）
- Nginx 站点配置：`/etc/nginx/conf.d/fastapi-admin.conf`
- Compose 项目名：`fastapi-admin`；容器：`fastapi-admin-api-1`、`fastapi-admin-mysql-1`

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

# 更新后端代码后：重新构建并滚动启动
docker compose --env-file .env.production build api
docker compose --env-file .env.production run --rm api alembic upgrade head
docker compose --env-file .env.production up -d api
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

## 安全与回滚

- 不要执行 `docker compose down -v`，`-v` 会删除 MySQL 数据卷。
- 应用发布失败时保留卷和数据，回退代码后重新 `build`、`up -d api`。
- Nginx 配置先执行 `nginx -t`；校验失败时不要 reload，直接修复或删除本项目新增的配置文件。
- 仓库中的 `env.production.example` 只含占位符，服务器上的 `.env.production` 权限保持 600。
- 当前按 IP + HTTP 方式提供服务；后续绑定域名后应配置 HTTPS（如 Certbot）并把 CORS 收紧到正式前端域名。
