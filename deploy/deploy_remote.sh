#!/usr/bin/env bash
# 由 GitHub Actions 通过 SSH 在服务器部署目录执行；需要环境变量 API_IMAGE。
# 步骤：检查配置 -> 拉取镜像 -> 数据库迁移 -> 重启 api/worker -> 健康检查。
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

export API_IMAGE
docker compose --env-file .env.production pull api worker
docker logout ghcr.io >/dev/null 2>&1 || true
docker compose --env-file .env.production run --rm api alembic upgrade head
docker compose --env-file .env.production run --rm api python scripts/seed.py
docker compose --env-file .env.production up -d api worker

for _ in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:8000/api/v1/health >/dev/null 2>&1; then
    docker compose --env-file .env.production ps
    exit 0
  fi
  sleep 2
done

echo "健康检查未通过，请查看 api 日志" >&2
docker compose --env-file .env.production logs --tail=100 api >&2 || true
exit 1
