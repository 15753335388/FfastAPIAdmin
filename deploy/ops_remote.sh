#!/usr/bin/env bash
# 由 GitHub Actions ops.yml 通过 SSH 在服务器执行。
# 用法：
#   ops_remote.sh test-connection   只读检查服务器环境
#   ops_remote.sh apply-env         从 stdin 读取白名单 KEY=VALUE，更新 .env.production 并重启 api/worker
set -euo pipefail

DEPLOY_DIR="${DEPLOY_DIR:-/opt/fastapi-admin/deploy}"
MODE="${1:-}"

case "$MODE" in
test-connection)
  echo "== 服务器 =="
  echo "host: $(hostname)"
  if [[ -f /etc/os-release ]]; then
    # shellcheck disable=SC1091
    . /etc/os-release
    echo "os: ${PRETTY_NAME:-unknown}"
  fi
  echo "== Docker / Nginx =="
  docker --version 2>&1 || true
  docker compose version 2>&1 || true
  echo "docker: $(systemctl is-active docker 2>&1 || true)"
  echo "nginx: $(systemctl is-active nginx 2>&1 || true)"
  nginx -t 2>&1 | tail -1 || true
  echo "== 部署目录 =="
  if [[ -f "$DEPLOY_DIR/.env.production" ]]; then
    echo "env: $DEPLOY_DIR/.env.production 存在"
    echo "env_keys: $(grep -cE '^[A-Z0-9_]+=' "$DEPLOY_DIR/.env.production" || true)"
  else
    echo "env: 缺少 $DEPLOY_DIR/.env.production"
  fi
  if [[ -f "$DEPLOY_DIR/docker-compose.yml" ]]; then
    echo "compose: 存在"
    (cd "$DEPLOY_DIR" && docker compose --env-file .env.production ps 2>/dev/null || true)
  else
    echo "compose: 缺少 $DEPLOY_DIR/docker-compose.yml"
  fi
  echo "== 网络 =="
  code="$(curl -s -o /dev/null -m 8 -w '%{http_code}' https://ghcr.io || true)"
  if [[ -n "$code" && "$code" != "000" ]]; then
    echo "ghcr: reachable (HTTP $code)"
  else
    echo "ghcr: unreachable"
  fi
  echo "== 资源 =="
  df -h / | tail -1
  free -m | head -2
  ;;

apply-env)
  cd "$DEPLOY_DIR"
  if [[ ! -f .env.production ]]; then
    echo "缺少 .env.production" >&2
    exit 1
  fi
  TMP_INPUT="$(mktemp)"
  TMP_PY="$(mktemp)"
  trap 'rm -f "$TMP_INPUT" "$TMP_PY"' EXIT
  cat > "$TMP_INPUT"
  cat > "$TMP_PY" <<'PY'
import os, re, shutil, sys
from pathlib import Path

env_path = Path(".env.production")
allowed = {
    "EMAIL_BACKEND", "SMTP_HOST", "SMTP_PORT", "SMTP_USERNAME", "SMTP_PASSWORD",
    "SMTP_FROM", "SMTP_FROM_NAME", "SMTP_USE_TLS", "SMTP_START_TLS", "SMTP_TIMEOUT",
    "CORS_ORIGINS",
}
updates = {}
raw = Path(sys.argv[1]).read_text(encoding="utf-8")
for line in raw.splitlines():
    if not line.strip():
        continue
    if "=" not in line:
        print("忽略无 '=' 的行", file=sys.stderr)
        continue
    key, value = line.split("=", 1)
    key = key.strip()
    if not re.fullmatch(r"[A-Z0-9_]+", key):
        print(f"非法配置键：{key}", file=sys.stderr)
        sys.exit(2)
    if key not in allowed:
        print(f"不允许通过前端修改的配置键：{key}", file=sys.stderr)
        sys.exit(2)
    updates[key] = value.rstrip("\r\n")

if not updates:
    print("没有需要更新的配置", file=sys.stderr)
    sys.exit(2)

lines = env_path.read_text(encoding="utf-8").splitlines()
updated_keys = set()
new_lines = []
for line in lines:
    m = re.match(r"^([A-Z0-9_]+)=", line)
    if m and m.group(1) in updates:
        key = m.group(1)
        new_lines.append(f"{key}={updates[key]}")
        updated_keys.add(key)
    else:
        new_lines.append(line)
for key, value in updates.items():
    if key not in updated_keys:
        new_lines.append(f"{key}={value}")
shutil.copy2(env_path, env_path.with_suffix(".production.bak"))
env_path.write_text("\n".join(new_lines).rstrip("\n") + "\n", encoding="utf-8")
os.chmod(env_path, 0o600)
print(f"已更新白名单配置：{', '.join(sorted(updates))}")
PY
  python3 "$TMP_PY" "$TMP_INPUT"
  docker compose --env-file .env.production config --quiet
  docker compose --env-file .env.production up -d api worker
  for _ in $(seq 1 30); do
    if curl -fsS http://127.0.0.1:8000/api/v1/health >/dev/null 2>&1; then
      echo "配置已应用，健康检查通过"
      exit 0
    fi
    sleep 2
  done
  echo "配置已写入但健康检查未通过，请查看 api 日志" >&2
  docker compose --env-file .env.production logs --tail=100 api >&2 || true
  exit 1
  ;;

*)
  echo "用法: $0 test-connection | apply-env" >&2
  exit 2
  ;;
esac
