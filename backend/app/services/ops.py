"""运维发布中心服务：脱敏配置读写、GitHub Actions 代理与 Secrets 同步。"""

import json
import logging
import re
from datetime import UTC, datetime

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import (
    SecretCryptoError,
    decrypt_secret,
    derive_ssh_public_key,
    encrypt_secret,
)
from app.core.exceptions import AppError, ErrorCode
from app.models.ops import DeployRecord, OpsConfig
from app.models.user import User
from app.repositories.deploy import DeployRecordRepository
from app.repositories.ops import OpsConfigRepository
from app.schemas.ops import (
    DeployHistoryPage,
    DeployRecordOut,
    OpsConfigOut,
    OpsConfigUpdate,
    OpsSyncResult,
    PipelineJobOut,
    PipelineRerunRequest,
    PipelineRunDetailOut,
    PipelineRunOut,
    PipelineRunPage,
    PipelineTriggerOut,
    PipelineTriggerRequest,
    RollbackRequest,
)
from app.services.common import commit_or_conflict
from app.services.github_actions import GitHubClient, GitHubSettings
from app.utils.time import utcnow

logger = logging.getLogger(__name__)

# 允许通过前端写入服务器的白名单键（其余键只在服务器 .env.production 维护）
SERVER_ENV_WHITELIST = (
    "EMAIL_BACKEND",
    "SMTP_HOST",
    "SMTP_PORT",
    "SMTP_USERNAME",
    "SMTP_PASSWORD",
    "SMTP_FROM",
    "SMTP_FROM_NAME",
    "SMTP_USE_TLS",
    "SMTP_START_TLS",
    "SMTP_TIMEOUT",
    "CORS_ORIGINS",
)

_REQUIRED_COLUMNS = {
    "github_workflow",
    "github_branch",
    "deploy_port",
    "deploy_auth_type",
    "deploy_dir",
    "web_root",
    "email_backend",
    "smtp_port",
    "smtp_from_name",
    "smtp_use_tls",
    "smtp_start_tls",
    "smtp_timeout",
}


_IMAGE_TAG_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,127}$")


def _parse_gh_time(value: str | None) -> datetime | None:
    """把 GitHub 返回的 UTC ISO 时间转为数据库使用的 UTC 朴素时间。"""
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(UTC).replace(tzinfo=None)
    return parsed


def _run_status(run: dict) -> str:
    if run.get("status") == "completed":
        conclusion = run.get("conclusion")
        if conclusion == "success":
            return "success"
        if conclusion == "cancelled":
            return "cancelled"
        return "failed"
    if run.get("status") == "in_progress":
        return "running"
    return "pending"


def _tag_from_sha(sha: str | None) -> str | None:
    if not sha or len(sha) < 12:
        return None
    return f"sha-{sha[:12]}"


def _bad_request(message: str) -> AppError:
    return AppError(ErrorCode.BAD_REQUEST, message, status_code=400)


class OpsService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        github_transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.session = session
        self.configs = OpsConfigRepository(session)
        self.deploys = DeployRecordRepository(session)
        self.github_transport = github_transport

    # ---------- 配置读写 ----------
    async def _get_row(self) -> OpsConfig | None:
        return await self.configs.get_config()

    def _to_out(self, row: OpsConfig | None) -> OpsConfigOut:
        default = OpsConfig()
        row = row or default
        public_key = None
        if row.deploy_ssh_key_enc:
            try:
                public_key = derive_ssh_public_key(decrypt_secret(row.deploy_ssh_key_enc))
            except (SecretCryptoError, ValueError):
                public_key = None
        cors: list[str] = []
        if row.cors_origins:
            try:
                parsed = json.loads(row.cors_origins)
                if isinstance(parsed, list):
                    cors = [str(item) for item in parsed]
            except (TypeError, ValueError):
                cors = []
        return OpsConfigOut(
            github_owner=row.github_owner,
            github_repo=row.github_repo,
            github_workflow=row.github_workflow or "ci-cd.yml",
            github_branch=row.github_branch or "main",
            has_github_token=bool(row.github_token_enc),
            deploy_host=row.deploy_host,
            deploy_port=row.deploy_port or 22,
            deploy_user=row.deploy_user,
            deploy_auth_type=row.deploy_auth_type or "key",
            has_ssh_key=bool(row.deploy_ssh_key_enc),
            has_ssh_password=bool(row.deploy_ssh_password_enc),
            ssh_public_key=public_key,
            deploy_dir=row.deploy_dir or "/opt/fastapi-admin/deploy",
            web_root=row.web_root or "/var/www/fastapi-admin",
            public_url=row.public_url,
            email_backend=row.email_backend or "console",
            smtp_host=row.smtp_host,
            smtp_port=row.smtp_port or 587,
            smtp_username=row.smtp_username,
            has_smtp_password=bool(row.smtp_password_enc),
            smtp_from=row.smtp_from,
            smtp_from_name=row.smtp_from_name or "FastAPI Admin",
            smtp_use_tls=bool(row.smtp_use_tls),
            smtp_start_tls=bool(row.smtp_start_tls),
            smtp_timeout=row.smtp_timeout or 15,
            cors_origins=cors,
            last_sync_at=row.last_sync_at if row.id else None,
            last_sync_status=row.last_sync_status if row.id else None,
            last_sync_message=row.last_sync_message if row.id else None,
            last_test_run_id=row.last_test_run_id if row.id else None,
            last_apply_run_id=row.last_apply_run_id if row.id else None,
            updated_by_username=row.updated_by_username if row.id else None,
            updated_at=row.updated_at if row.id else None,
        )

    async def get_config(self) -> OpsConfigOut:
        return self._to_out(await self._get_row())

    def _encrypt_or_raise(self, value: str, label: str) -> str:
        try:
            return encrypt_secret(value)
        except SecretCryptoError as exc:
            raise _bad_request(str(exc)) from exc

    def _decrypt_or_raise(self, token: str | None) -> str:
        try:
            return decrypt_secret(token)
        except SecretCryptoError as exc:
            raise _bad_request(str(exc)) from exc

    async def update_config(self, payload: OpsConfigUpdate, actor: User) -> OpsConfigOut:
        row = await self._get_row()
        if row is None:
            row = OpsConfig(
                github_workflow="ci-cd.yml",
                github_branch="main",
                deploy_port=22,
                deploy_auth_type="key",
                deploy_dir="/opt/fastapi-admin/deploy",
                web_root="/var/www/fastapi-admin",
                email_backend="console",
                smtp_port=587,
                smtp_from_name="FastAPI Admin",
                smtp_use_tls=False,
                smtp_start_tls=True,
                smtp_timeout=15,
            )
            self.session.add(row)

        data = payload.model_dump(exclude_unset=True)
        for field in (
            "github_token",
            "deploy_ssh_key",
            "deploy_ssh_password",
            "smtp_password",
            "clear_github_token",
            "clear_deploy_ssh_key",
            "clear_deploy_ssh_password",
            "clear_smtp_password",
        ):
            data.pop(field, None)

        for field, value in data.items():
            if value is None:
                if field in _REQUIRED_COLUMNS:
                    raise _bad_request(f"字段 {field} 不能为空")
                setattr(row, field, None)
            elif field == "cors_origins":
                row.cors_origins = json.dumps(value, ensure_ascii=False)
            else:
                setattr(row, field, value)

        if payload.clear_github_token:
            row.github_token_enc = None
        if payload.github_token:
            row.github_token_enc = self._encrypt_or_raise(payload.github_token, "GitHub Token")
        if payload.clear_deploy_ssh_key:
            row.deploy_ssh_key_enc = None
        if payload.deploy_ssh_key:
            try:
                derive_ssh_public_key(payload.deploy_ssh_key)
            except ValueError as exc:
                raise _bad_request(str(exc)) from exc
            row.deploy_ssh_key_enc = self._encrypt_or_raise(payload.deploy_ssh_key, "SSH 私钥")
        if payload.clear_deploy_ssh_password:
            row.deploy_ssh_password_enc = None
        if payload.deploy_ssh_password:
            row.deploy_ssh_password_enc = self._encrypt_or_raise(
                payload.deploy_ssh_password, "SSH 密码"
            )
        if payload.clear_smtp_password:
            row.smtp_password_enc = None
        if payload.smtp_password:
            row.smtp_password_enc = self._encrypt_or_raise(payload.smtp_password, "SMTP 密码")

        if row.smtp_use_tls and row.smtp_start_tls:
            raise _bad_request("SMTP_USE_TLS 与 SMTP_START_TLS 不能同时开启")
        if row.email_backend == "smtp" and (not row.smtp_host or not row.smtp_from):
            raise _bad_request("EMAIL_BACKEND=smtp 时必须填写 SMTP_HOST 与 SMTP_FROM")
        if (
            row.deploy_auth_type == "key"
            and row.deploy_ssh_password_enc
            and not row.deploy_ssh_key_enc
        ):
            # 允许先保存草稿，但给出明确提示以外不阻断；真正校验在同步/操作阶段
            pass
        if row.deploy_auth_type not in ("key", "password"):
            raise _bad_request("认证方式仅支持 key 或 password")

        row.updated_by_id = actor.id
        row.updated_by_username = actor.username
        await commit_or_conflict(self.session, "保存运维配置失败，请稍后重试")
        return self._to_out(row)

    # ---------- GitHub 客户端 ----------
    def _image_repo(self, row: OpsConfig) -> str:
        owner = (row.github_owner or "").lower()
        return f"ghcr.io/{owner}/fastapi-admin-api"

    def _github_client(self, row: OpsConfig) -> GitHubClient:
        if not row.github_owner or not row.github_repo:
            raise _bad_request("请先配置 GitHub 仓库 owner 与 repo")
        token = self._decrypt_or_raise(row.github_token_enc)
        if not token:
            raise _bad_request("请先配置 GitHub Token")
        settings = GitHubSettings(
            owner=row.github_owner,
            repo=row.github_repo,
            token=token,
            workflow=row.github_workflow or "ci-cd.yml",
            branch=row.github_branch or "main",
        )
        return GitHubClient(settings, transport=self.github_transport)

    async def _require_row(self) -> OpsConfig:
        row = await self._get_row()
        if row is None:
            raise _bad_request("请先完成运维发布配置")
        return row

    async def list_runs(
        self,
        *,
        workflow: str | None = None,
        branch: str | None = None,
        status: str | None = None,
        page: int = 1,
        per_page: int = 20,
    ) -> PipelineRunPage:
        row = await self._require_row()
        client = self._github_client(row)
        data = await client.list_runs(
            workflow_key=workflow, branch=branch, status=status, page=page, per_page=per_page
        )
        return PipelineRunPage(
            total=data["total"],
            items=[PipelineRunOut.model_validate(item) for item in data["items"]],
        )

    async def get_run_detail(self, run_id: int) -> PipelineRunDetailOut:
        row = await self._require_row()
        client = self._github_client(row)
        jobs = await client.get_run_jobs(run_id)
        return PipelineRunDetailOut(
            run_id=run_id,
            jobs=[PipelineJobOut.model_validate(job) for job in jobs],
        )

    async def trigger(self, payload: PipelineTriggerRequest, actor: User) -> PipelineTriggerOut:
        row = await self._require_row()
        client = self._github_client(row)
        ref = payload.ref or row.github_branch or "main"
        if payload.workflow == "ci-cd":
            inputs = {"deploy": "true" if payload.deploy else "false"}
            message = f"已触发 CI/CD 流水线（deploy={'true' if payload.deploy else 'false'}）"
        else:
            if payload.operation is None:
                raise _bad_request("运维流水线必须指定 operation")
            inputs = {"operation": payload.operation}
            message = f"已触发运维流水线（{payload.operation}）"

        await client.dispatch_workflow(payload.workflow, ref=ref, inputs=inputs)

        run_id: int | None = None
        html_url: str | None = None
        run_info: dict | None = None
        try:
            latest = await client.list_runs(workflow_key=payload.workflow, branch=ref, per_page=5)
            candidates = [
                item for item in latest["items"] if item.get("event") == "workflow_dispatch"
            ]
            if candidates:
                run_info = candidates[0]
                run_id = run_info["id"]
                html_url = run_info.get("html_url")
        except AppError:
            # 触发已成功；最新运行查询失败不影响返回
            pass

        changed = False
        if payload.workflow == "ops" and run_id is not None:
            if payload.operation == "test-connection":
                row.last_test_run_id = run_id
            elif payload.operation == "apply-env":
                row.last_apply_run_id = run_id
            changed = True
        if payload.workflow == "ci-cd" and payload.deploy:
            head_sha = (run_info or {}).get("head_sha") or ""
            record = DeployRecord(
                action="deploy",
                trigger="manual",
                workflow_run_id=run_id,
                image_repo=self._image_repo(row) if row.github_owner else None,
                image_tag=_tag_from_sha(head_sha),
                branch=ref,
                commit_sha=head_sha or None,
                commit_title=((run_info or {}).get("display_title") or "")[:255] or None,
                note=(payload.note or "")[:255],
                status=_run_status(run_info) if run_info else "pending",
                operator_id=actor.id,
                operator_username=actor.username,
                started_at=_parse_gh_time((run_info or {}).get("created_at")),
            )
            self.session.add(record)
            changed = True
        if changed:
            await commit_or_conflict(self.session, "更新运维运行记录失败，请稍后重试")
        logger.info("用户 %s 触发工作流 %s ref=%s", actor.username, payload.workflow, ref)
        return PipelineTriggerOut(message=message, run_id=run_id, html_url=html_url)

    async def rerun(self, run_id: int, payload: PipelineRerunRequest, actor: User) -> str:
        row = await self._require_row()
        client = self._github_client(row)
        await client.rerun_run(run_id, failed_only=payload.failed_only)
        logger.info(
            "用户 %s 重跑运行 %s failed_only=%s", actor.username, run_id, payload.failed_only
        )
        return "已提交重跑请求"

    # ---------- 部署历史与回滚 ----------
    async def _sync_deployments(self, row: OpsConfig) -> None:
        """从 GitHub 同步运行状态并导入 main 推送/手动部署记录；失败不阻断历史查询。"""
        if not (row.github_owner and row.github_repo and row.github_token_enc):
            return
        try:
            client = self._github_client(row)
            data = await client.list_runs(per_page=50)
        except AppError as exc:
            logger.info("跳过部署历史同步：%s", exc.message)
            return

        existing = await self.deploys.list_with_run_ids()
        by_run: dict[int, DeployRecord] = {
            item.workflow_run_id: item for item in existing if item.workflow_run_id is not None
        }
        changed = False
        dispatch_checks = 0
        default_branch = row.github_branch or "main"
        repo = self._image_repo(row)

        for run in data["items"]:
            run_id = run.get("id")
            if not run_id:
                continue
            record = by_run.get(run_id)
            if record is not None:
                new_status = _run_status(run)
                if record.status != new_status:
                    record.status = new_status
                    changed = True
                started = _parse_gh_time(run.get("created_at"))
                if started and record.started_at is None:
                    record.started_at = started
                    changed = True
                if new_status in ("success", "failed", "cancelled"):
                    finished = _parse_gh_time(run.get("updated_at"))
                    if finished and record.finished_at != finished:
                        record.finished_at = finished
                        changed = True
                title = (run.get("display_title") or "")[:255]
                if title and not record.commit_title:
                    record.commit_title = title
                    changed = True
                continue

            path = run.get("workflow_path") or ""
            if not (path.endswith("/ci-cd.yml") or path == "ci-cd.yml"):
                continue
            if run.get("head_branch") != default_branch:
                continue
            status = _run_status(run)
            if status != "success":
                continue
            event = run.get("event")
            if event == "push":
                trigger = "push"
            elif event == "workflow_dispatch":
                # 只检查最近少量通过 GitHub 页面手动触发的运行，确认部署作业成功
                if dispatch_checks >= 5:
                    continue
                dispatch_checks += 1
                try:
                    jobs = await client.get_run_jobs(run_id)
                except AppError:
                    continue
                deployed = any(
                    (job.get("name") or "").startswith("部署到生产服务器")
                    and job.get("conclusion") == "success"
                    for job in jobs
                )
                if not deployed:
                    continue
                trigger = "manual"
            else:
                continue

            head_sha = run.get("head_sha") or ""
            created = _parse_gh_time(run.get("created_at"))
            record = DeployRecord(
                action="deploy",
                trigger=trigger,
                workflow_run_id=run_id,
                image_repo=repo,
                image_tag=_tag_from_sha(head_sha),
                branch=default_branch,
                commit_sha=head_sha or None,
                commit_title=(run.get("display_title") or "")[:255] or None,
                note="",
                status="success",
                operator_username=run.get("actor"),
                started_at=created,
                finished_at=_parse_gh_time(run.get("updated_at")) or created,
            )
            if created is not None:
                record.created_at = created
            self.session.add(record)
            by_run[run_id] = record
            changed = True

        if changed:
            await commit_or_conflict(self.session, "同步部署历史失败，请稍后重试")

    async def list_deployments(self, *, page: int, page_size: int) -> DeployHistoryPage:
        row = await self._get_row()
        if row is not None:
            await self._sync_deployments(row)
        items, total = await self.deploys.list_page(page=page, page_size=page_size)
        return DeployHistoryPage(
            total=total,
            items=[DeployRecordOut.model_validate(item) for item in items],
        )

    async def rollback(
        self, record_id: int, payload: RollbackRequest, actor: User
    ) -> DeployRecordOut:
        row = await self._require_row()
        record = await self.deploys.get_by_id(record_id)
        if record is None:
            raise AppError(ErrorCode.NOT_FOUND, "部署记录不存在", status_code=404)
        if record.status != "success":
            raise _bad_request("只有成功完成的部署可以回滚")
        image_tag = record.image_tag or ""
        if not _IMAGE_TAG_PATTERN.fullmatch(image_tag):
            raise _bad_request("该部署记录缺少可回滚的镜像版本")
        client = self._github_client(row)
        ref = row.github_branch or "main"

        await client.dispatch_workflow("deploy-image", ref=ref, inputs={"image_tag": image_tag})
        run_id: int | None = None
        try:
            latest = await client.list_runs(workflow_key="deploy-image", branch=ref, per_page=5)
            candidates = [
                item for item in latest["items"] if item.get("event") == "workflow_dispatch"
            ]
            if candidates:
                run_id = candidates[0]["id"]
        except AppError:
            pass

        note = (payload.note or "").strip() or f"回滚至 {image_tag}"
        new_record = DeployRecord(
            action="rollback",
            trigger="manual",
            workflow_run_id=run_id,
            image_repo=self._image_repo(row),
            image_tag=image_tag,
            branch=ref,
            commit_sha=record.commit_sha,
            commit_title=record.commit_title,
            note=note[:255],
            status="pending",
            operator_id=actor.id,
            operator_username=actor.username,
            source_record_id=record.id,
        )
        self.session.add(new_record)
        await commit_or_conflict(self.session, "创建回滚记录失败，请稍后重试")
        logger.info(
            "用户 %s 触发回滚：记录 %s，目标镜像 %s",
            actor.username,
            record_id,
            image_tag,
        )
        fresh = await self.deploys.get_by_id(new_record.id)
        return DeployRecordOut.model_validate(fresh or new_record)

    # ---------- Secrets 同步 ----------
    def _secret_values(self, row: OpsConfig) -> dict[str, str]:
        missing: list[str] = []
        if not row.deploy_host:
            missing.append("部署主机")
        if not row.deploy_user:
            missing.append("SSH 用户")
        if row.deploy_auth_type == "key" and not row.deploy_ssh_key_enc:
            missing.append("SSH 私钥")
        if row.deploy_auth_type == "password" and not row.deploy_ssh_password_enc:
            missing.append("SSH 密码")
        if missing:
            raise _bad_request("同步 GitHub Secrets 前请先配置：" + "、".join(missing))

        values: dict[str, str] = {
            "DEPLOY_HOST": row.deploy_host or "",
            "DEPLOY_PORT": str(row.deploy_port or 22),
            "DEPLOY_USER": row.deploy_user or "",
            "DEPLOY_AUTH_METHOD": row.deploy_auth_type or "key",
            "EMAIL_BACKEND": row.email_backend or "console",
            "SMTP_PORT": str(row.smtp_port or 587),
            "SMTP_FROM_NAME": row.smtp_from_name or "FastAPI Admin",
            "SMTP_USE_TLS": "true" if row.smtp_use_tls else "false",
            "SMTP_START_TLS": "true" if row.smtp_start_tls else "false",
            "SMTP_TIMEOUT": str(row.smtp_timeout or 15),
        }
        optional_secrets = {
            "DEPLOY_SSH_KEY": row.deploy_ssh_key_enc,
            "DEPLOY_SSH_PASSWORD": row.deploy_ssh_password_enc,
            "SMTP_PASSWORD": row.smtp_password_enc,
        }
        for name, cipher in optional_secrets.items():
            if cipher:
                value = self._decrypt_or_raise(cipher)
                if value:
                    values[name] = value
        optional_plain = {
            "SMTP_HOST": row.smtp_host,
            "SMTP_USERNAME": row.smtp_username,
            "SMTP_FROM": row.smtp_from,
            "CORS_ORIGINS": row.cors_origins,
        }
        for name, value in optional_plain.items():
            if value:
                values[name] = value
        return values

    async def sync_secrets(self, actor: User) -> OpsSyncResult:
        row = await self._require_row()
        client = self._github_client(row)
        try:
            values = self._secret_values(row)
            synced = await client.sync_secrets(values)
        except AppError as exc:
            await self._record_sync(row, status="failed", message=exc.message[:500])
            raise
        except Exception as exc:  # noqa: BLE001 - 记录失败后继续抛出业务异常
            logger.warning("同步 GitHub Secrets 失败：%s", type(exc).__name__)
            await self._record_sync(row, status="failed", message="同步 GitHub Secrets 失败")
            raise _bad_request("同步 GitHub Secrets 失败，请检查配置与网络") from exc
        await self._record_sync(
            row, status="success", message=f"已同步 {len(synced)} 个 Secret：{', '.join(synced)}"
        )
        logger.info("用户 %s 同步 GitHub Secrets：%s", actor.username, ", ".join(synced))
        return OpsSyncResult(synced=synced, message="已同步到 GitHub Secrets")

    async def _record_sync(self, row: OpsConfig, *, status: str, message: str) -> None:
        row.last_sync_at = utcnow()
        row.last_sync_status = status
        row.last_sync_message = message[:500]
        await commit_or_conflict(self.session, "更新同步状态失败，请稍后重试")
