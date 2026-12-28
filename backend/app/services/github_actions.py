"""GitHub Actions REST API 客户端（后端代理，避免在前端暴露 PAT）。

职责：查询运行/作业、触发白名单工作流、重跑运行、用 libsodium sealed-box 加密后
写入固定名称的仓库 Actions Secrets。所有上游错误统一转换为 AppError（不使用 401，
避免前端误判为自身登录过期）。
"""

import base64
from dataclasses import dataclass
from urllib.parse import quote

import httpx
from nacl import encoding, public

from app.core.exceptions import AppError, ErrorCode

GITHUB_API_BASE = "https://api.github.com"


@dataclass(frozen=True)
class GitHubSettings:
    owner: str
    repo: str
    token: str
    workflow: str = "ci-cd.yml"
    branch: str = "main"


class GitHubClient:
    """极简 GitHub Actions 客户端；transport 可注入便于测试。"""

    def __init__(
        self,
        config: GitHubSettings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 15.0,
    ) -> None:
        self.config = config
        self.transport = transport
        self.timeout = timeout

    @property
    def repo_path(self) -> str:
        return f"/repos/{quote(self.config.owner, safe='')}/{quote(self.config.repo, safe='')}"

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.config.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "fastapi-admin-ops",
        }

    def _raise_for_status(self, response: httpx.Response) -> None:
        status = response.status_code
        if status < 400:
            return
        detail = ""
        try:
            body = response.json()
            if isinstance(body, dict):
                detail = str(body.get("message") or "")
        except ValueError:
            detail = ""
        if status == 401:
            message = "GitHub Token 无效或已过期，请检查运维配置"
        elif status == 403:
            message = "GitHub Token 权限不足或已触发 API 限流"
        elif status == 404:
            message = "GitHub 仓库或工作流不存在，请检查 owner/repo/workflow 配置"
        elif status == 422:
            message = f"GitHub 请求参数校验失败：{detail or '请检查分支与工作流输入'}"
        elif status == 429:
            message = "GitHub API 请求过于频繁，请稍后重试"
        else:
            message = f"GitHub API 请求失败（HTTP {status}）"
        raise AppError(
            ErrorCode.SERVICE_UNAVAILABLE,
            message[:300],
            status_code=502,
        )

    async def _request(self, method: str, url: str, **kwargs) -> httpx.Response:
        try:
            async with httpx.AsyncClient(
                base_url=GITHUB_API_BASE,
                headers=self._headers(),
                timeout=self.timeout,
                transport=self.transport,
            ) as client:
                response = await client.request(method, url, **kwargs)
        except httpx.HTTPError as exc:
            raise AppError(
                ErrorCode.SERVICE_UNAVAILABLE,
                "无法连接 GitHub API，请稍后重试",
                status_code=502,
            ) from exc
        self._raise_for_status(response)
        return response

    def workflow_file(self, workflow_key: str) -> str:
        if workflow_key == "ops":
            return "ops.yml"
        if workflow_key == "deploy-image":
            return "deploy-image.yml"
        return self.config.workflow or "ci-cd.yml"

    async def list_runs(
        self,
        *,
        workflow_key: str | None = None,
        branch: str | None = None,
        status: str | None = None,
        page: int = 1,
        per_page: int = 20,
    ) -> dict:
        params: dict[str, object] = {"page": page, "per_page": per_page}
        if branch:
            params["branch"] = branch
        if status:
            params["status"] = status
        if workflow_key in ("ci-cd", "ops", "deploy-image"):
            file = self.workflow_file(workflow_key)
            url = f"{self.repo_path}/actions/workflows/{quote(file, safe='')}/runs"
        else:
            url = f"{self.repo_path}/actions/runs"
        response = await self._request("GET", url, params=params)
        data = response.json()
        items = []
        for run in data.get("workflow_runs", []):
            actor = run.get("triggering_actor") or run.get("actor") or {}
            items.append(
                {
                    "id": run.get("id"),
                    "run_number": run.get("run_number"),
                    "name": run.get("name") or "",
                    "workflow_path": run.get("path"),
                    "event": run.get("event"),
                    "head_branch": run.get("head_branch"),
                    "head_sha": run.get("head_sha") or "",
                    "display_title": run.get("display_title"),
                    "status": run.get("status"),
                    "conclusion": run.get("conclusion"),
                    "html_url": run.get("html_url"),
                    "created_at": run.get("created_at"),
                    "updated_at": run.get("updated_at"),
                    "actor": actor.get("login") if isinstance(actor, dict) else None,
                }
            )
        return {"total": int(data.get("total_count") or 0), "items": items}

    async def get_run_jobs(self, run_id: int) -> list[dict]:
        url = f"{self.repo_path}/actions/runs/{run_id}/jobs"
        response = await self._request("GET", url, params={"per_page": 100})
        jobs = []
        for job in response.json().get("jobs", []):
            jobs.append(
                {
                    "id": job.get("id"),
                    "name": job.get("name") or "",
                    "status": job.get("status"),
                    "conclusion": job.get("conclusion"),
                    "started_at": job.get("started_at"),
                    "completed_at": job.get("completed_at"),
                    "html_url": job.get("html_url"),
                    "steps": [
                        {
                            "number": step.get("number"),
                            "name": step.get("name") or "",
                            "status": step.get("status"),
                            "conclusion": step.get("conclusion"),
                            "started_at": step.get("started_at"),
                            "completed_at": step.get("completed_at"),
                        }
                        for step in job.get("steps", [])
                    ],
                }
            )
        return jobs

    async def dispatch_workflow(
        self, workflow_key: str, *, ref: str, inputs: dict[str, str]
    ) -> None:
        file = self.workflow_file(workflow_key)
        url = f"{self.repo_path}/actions/workflows/{quote(file, safe='')}/dispatches"
        body = {"ref": ref, "inputs": {key: str(value) for key, value in inputs.items()}}
        await self._request("POST", url, json=body)

    async def rerun_run(self, run_id: int, *, failed_only: bool) -> None:
        suffix = "rerun-failed-jobs" if failed_only else "rerun"
        url = f"{self.repo_path}/actions/runs/{run_id}/{suffix}"
        await self._request("POST", url)

    async def _get_public_key(self) -> tuple[str, str]:
        response = await self._request("GET", f"{self.repo_path}/actions/secrets/public-key")
        data = response.json()
        return str(data["key_id"]), str(data["key"])

    async def put_secret(self, name: str, value: str, *, key_id: str, public_key: str) -> None:
        encrypted = _seal_secret(public_key, value)
        url = f"{self.repo_path}/actions/secrets/{quote(name, safe='')}"
        await self._request("PUT", url, json={"encrypted_value": encrypted, "key_id": key_id})

    async def sync_secrets(self, values: dict[str, str]) -> list[str]:
        """把白名单 Secret 写入仓库；values 由调用方构造，只含非空值。"""
        key_id, public_key = await self._get_public_key()
        synced: list[str] = []
        for name, value in values.items():
            await self.put_secret(name, value, key_id=key_id, public_key=public_key)
            synced.append(name)
        return synced


def _seal_secret(public_key_b64: str, value: str) -> str:
    """使用仓库公钥按 libsodium sealed-box 加密 Secret 值并返回 base64。"""
    key = public.PublicKey(public_key_b64.encode("utf-8"), encoder=encoding.Base64Encoder)
    sealed = public.SealedBox(key).encrypt(value.encode("utf-8"))
    return base64.b64encode(sealed).decode("utf-8")
