#!/usr/bin/env bash
# 由 GitHub Actions 通过 SSH 在服务器部署目录执行；需要环境变量 API_IMAGE。
# 步骤：检查配置 -> 发布前端静态文件 -> 同步 Nginx 配置 -> 拉取镜像 -> 数据库迁移/初始化 -> 重启 api/worker -> 健康检查。
set -euo pipefail

DEPLOY_DIR="${DEPLOY_DIR:-/opt/fastapi-admin/deploy}"
cd "$DEPLOY_DIR"

if [[ -z "${API_IMAGE:-}" ]]; then
  echo "API_IMAGE 未设置" >&2
  exit 1
fi

if [[ ! -f .env.production ]]; then
  echo "缺少 .env.production，请先在服务器准备生产配置" >&2
  exit 1
fi

for key in DATABASE_URL JWT_SECRET_KEY CELERY_BROKER_URL REDIS_URL; do
  if ! grep -q "^${key}=" .env.production; then
    echo "缺少 ${key}，请先更新 .env.production" >&2
    exit 1
  fi
done

# 1. 发布前端静态文件（构建产物由 CI 上传为 frontend-dist.tar.gz）
FRONTEND_ARCHIVE="${FRONTEND_ARCHIVE:-$DEPLOY_DIR/frontend-dist.tar.gz}"
WEB_ROOT="${WEB_ROOT:-/var/www/fastapi-admin}"
RELEASES_DIR="$DEPLOY_DIR/releases"
IMAGE_TAG="${API_IMAGE##*:}"
SAFE_TAG="$(printf '%s' "$IMAGE_TAG" | tr -c 'A-Za-z0-9._-' '_')"

publish_frontend() {
  local archive="$1"
  rm -rf "${WEB_ROOT}.new" "${WEB_ROOT}.old"
  mkdir -p "${WEB_ROOT}.new"
  tar -xzf "$archive" -C "${WEB_ROOT}.new"
  if [[ -d "$WEB_ROOT" ]]; then
    mv "$WEB_ROOT" "${WEB_ROOT}.old"
  fi
  mv "${WEB_ROOT}.new" "$WEB_ROOT"
  rm -rf "${WEB_ROOT}.old"
  chmod -R a+rX "$WEB_ROOT"
}

mkdir -p "$RELEASES_DIR"
if [[ -f "$FRONTEND_ARCHIVE" ]]; then
  # 保存本次版本的静态快照供后续回滚（最多保留最近 10 份）
  cp -f "$FRONTEND_ARCHIVE" "$RELEASES_DIR/frontend-${SAFE_TAG}.tar.gz"
  ls -1t "$RELEASES_DIR"/frontend-*.tar.gz 2>/dev/null | tail -n +11 | xargs -r rm -f
  publish_frontend "$FRONTEND_ARCHIVE"
  rm -f "$FRONTEND_ARCHIVE"
  echo "前端静态文件已发布到 ${WEB_ROOT}（快照：frontend-${SAFE_TAG}.tar.gz）"
elif [[ -n "${ROLLBACK_FRONTEND_TAG:-}" ]]; then
  SAFE_ROLLBACK_TAG="$(printf '%s' "$ROLLBACK_FRONTEND_TAG" | tr -c 'A-Za-z0-9._-' '_')"
  SNAPSHOT="$RELEASES_DIR/frontend-${SAFE_ROLLBACK_TAG}.tar.gz"
  if [[ -f "$SNAPSHOT" ]]; then
    publish_frontend "$SNAPSHOT"
    echo "已恢复前端快照：frontend-${SAFE_ROLLBACK_TAG}.tar.gz"
  else
    echo "警告：未找到版本 ${ROLLBACK_FRONTEND_TAG} 的前端快照，保持当前前端静态文件" >&2
  fi
else
  echo "未找到前端构建包 ${FRONTEND_ARCHIVE}，跳过前端发布"
fi

# 2. 同步 Nginx 配置并重载（配置无变化时不重载）
if command -v nginx >/dev/null 2>&1 && [[ -f "$DEPLOY_DIR/nginx/fastapi-admin.conf" ]]; then
  if ! cmp -s "$DEPLOY_DIR/nginx/fastapi-admin.conf" /etc/nginx/conf.d/fastapi-admin.conf; then
    cp -a /etc/nginx/conf.d/fastapi-admin.conf "/etc/nginx/conf.d/fastapi-admin.conf.bak.$(date +%s)" 2>/dev/null || true
    cp "$DEPLOY_DIR/nginx/fastapi-admin.conf" /etc/nginx/conf.d/fastapi-admin.conf
    rm -f /etc/nginx/sites-enabled/default
    nginx -t
    systemctl reload nginx
    echo "Nginx 配置已更新并重载"
  else
    echo "Nginx 配置无变化"
  fi
fi

# 3. 拉取镜像、迁移/初始化并重启服务
export API_IMAGE
docker compose --env-file .env.production pull api worker
docker logout ghcr.io >/dev/null 2>&1 || true
if [[ "${SKIP_MIGRATIONS:-false}" == "true" ]]; then
  echo "SKIP_MIGRATIONS=true，跳过数据库迁移与 seed（回滚仅切换镜像，保持当前数据库结构与数据）"
else
  docker compose --env-file .env.production run --rm api alembic upgrade head
  docker compose --env-file .env.production run --rm api python scripts/seed.py
fi
docker compose --env-file .env.production up -d api worker

# 4. 健康检查
for _ in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:8000/api/v1/health >/dev/null 2>&1; then
    if [[ -f "${WEB_ROOT}/index.html" ]]; then
      echo "前端入口存在：${WEB_ROOT}/index.html"
    else
      echo "警告：未找到 ${WEB_ROOT}/index.html，请确认前端构建包已上传" >&2
    fi
    docker compose --env-file .env.production ps
    exit 0
  fi
  sleep 2
done

echo "健康检查未通过，请查看 api 日志" >&2
docker compose --env-file .env.production logs --tail=100 api >&2 || true
exit 1
