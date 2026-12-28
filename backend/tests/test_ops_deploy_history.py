"""部署历史与回滚测试：GitHub 运行同步、手动部署记录、回滚触发与权限。"""

import json

import httpx
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_ops_service
from app.db.session import SessionLocal
from app.main import app
from app.models.ops import DeployRecord
from app.services.ops import OpsService
from tests.helpers import auth_headers, create_test_user, login


async def _super_headers(client) -> dict[str, str]:
    await create_test_user("root", is_superuser=True)
    return auth_headers((await login(client, "root"))["access_token"])


def _run(
    run_id: int,
    *,
    event: str,
    path: str,
    sha: str,
    status: str = "completed",
    conclusion: str | None = "success",
    branch: str = "main",
    title: str = "feat: demo",
    actor: str = "owner",
    created: str = "2026-12-28T08:00:00Z",
    updated: str = "2026-12-28T08:05:00Z",
) -> dict:
    return {
        "id": run_id,
        "run_number": run_id,
        "name": path.rsplit("/", 1)[-1],
        "path": path,
        "event": event,
        "head_branch": branch,
        "head_sha": sha,
        "display_title": title,
        "status": status,
        "conclusion": conclusion,
        "html_url": f"https://github.com/owner/repo/actions/runs/{run_id}",
        "created_at": created,
        "updated_at": updated,
        "triggering_actor": {"login": actor},
    }


def _history_transport() -> tuple[httpx.MockTransport, dict]:
    state: dict = {
        "runs": [
            _run(
                8001,
                event="push",
                path=".github/workflows/ci-cd.yml",
                sha="abcdef1234567890abcdef",
            ),
            _run(
                3001,
                event="push",
                path=".github/workflows/ci-cd.yml",
                sha="deadbeef000000001111",
                conclusion="failure",
                status="completed",
            ),
            _run(
                3002,
                event="pull_request",
                path=".github/workflows/ci-cd.yml",
                sha="9999999999999999aaaa",
            ),
        ],
        "dispatches": [],
        "pending_dispatch_run": None,
    }

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        method = request.method
        if path.endswith("/dispatches") and method == "POST":
            body = json.loads(request.content)
            state["dispatches"].append((path, body))
            if "deploy-image.yml" in path:
                state["runs"].insert(
                    0,
                    _run(
                        9100,
                        event="workflow_dispatch",
                        path=".github/workflows/deploy-image.yml",
                        sha="abcdef1234567890abcdef",
                        status="queued",
                        conclusion=None,
                        title="Deploy Image",
                    ),
                )
            else:
                state["runs"].insert(
                    0,
                    _run(
                        8002,
                        event="workflow_dispatch",
                        path=".github/workflows/ci-cd.yml",
                        sha="1111222233334444aaaa",
                        status="queued",
                        conclusion=None,
                        title="Manual deploy",
                    ),
                )
            return httpx.Response(204)
        if "/actions/workflows/" in path and path.endswith("/runs") and method == "GET":
            workflow = path.split("/actions/workflows/")[1].rsplit("/runs", 1)[0]
            items = [
                run
                for run in state["runs"]
                if run["path"].endswith("/" + workflow) and run["event"] == "workflow_dispatch"
            ]
            return httpx.Response(200, json={"total_count": len(items), "workflow_runs": items})
        if path.endswith("/actions/runs") and method == "GET":
            return httpx.Response(
                200,
                json={"total_count": len(state["runs"]), "workflow_runs": state["runs"]},
            )
        if path.endswith("/jobs") and method == "GET":
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "id": 1,
                            "name": "部署到生产服务器",
                            "status": "completed",
                            "conclusion": "success",
                            "steps": [],
                        }
                    ]
                },
            )
        return httpx.Response(404, json={"message": "not found"})

    return httpx.MockTransport(handler), state


def _override(transport: httpx.MockTransport):
    def factory(db: AsyncSession = Depends(get_db)) -> OpsService:
        return OpsService(db, github_transport=transport)

    return factory


async def _configure(client, headers) -> None:
    saved = await client.patch(
        "/api/v1/ops/config",
        headers=headers,
        json={
            "github_owner": "owner",
            "github_repo": "repo",
            "github_token": "token-value",
            "deploy_host": "8.8.8.8",
            "deploy_user": "root",
            "deploy_auth_type": "password",
            "deploy_ssh_password": "ssh-secret",
        },
    )
    assert saved.status_code == 200, saved.text


async def test_deploy_history_sync_manual_deploy_and_rollback(client):
    headers = await _super_headers(client)
    transport, state = _history_transport()
    app.dependency_overrides[get_ops_service] = _override(transport)
    try:
        await _configure(client, headers)

        # 首次查询：导入 main 分支成功的 push 部署，忽略 PR 与失败推送
        first = await client.get("/api/v1/ops/deployments", headers=headers)
        assert first.status_code == 200, first.text
        data = first.json()["data"]
        assert data["total"] == 1
        record = data["items"][0]
        assert record["action"] == "deploy"
        assert record["trigger"] == "push"
        assert record["image_tag"] == "sha-abcdef123456"
        assert record["status"] == "success"
        assert record["workflow_run_id"] == 8001
        assert record["operator_username"] == "owner"

        # 重复查询不重复导入
        second = await client.get("/api/v1/ops/deployments", headers=headers)
        assert second.json()["data"]["total"] == 1

        # 手动触发 deploy=true 创建 pending 记录并带变更说明
        trigger = await client.post(
            "/api/v1/ops/pipeline/runs",
            headers=headers,
            json={"workflow": "ci-cd", "deploy": True, "note": "发布新功能"},
        )
        assert trigger.status_code == 200, trigger.text
        push_dispatch = [body for path, body in state["dispatches"] if "ci-cd.yml" in path][-1]
        assert push_dispatch["inputs"] == {"deploy": "true"}

        listing = await client.get("/api/v1/ops/deployments", headers=headers)
        items = listing.json()["data"]["items"]
        assert listing.json()["data"]["total"] == 2
        manual = next(item for item in items if item["workflow_run_id"] == 8002)
        assert manual["action"] == "deploy"
        assert manual["trigger"] == "manual"
        assert manual["status"] == "pending"
        assert manual["note"] == "发布新功能"
        assert manual["image_tag"] == "sha-111122223333"
        assert manual["operator_username"] == "root"
        manual_id = manual["id"]

        # 运行完成（成功）后再次查询应同步状态
        for run in state["runs"]:
            if run["id"] == 8002:
                run["status"] = "completed"
                run["conclusion"] = "success"
                run["updated_at"] = "2026-12-28T08:10:00Z"
        synced = await client.get("/api/v1/ops/deployments", headers=headers)
        manual_after = next(
            item for item in synced.json()["data"]["items"] if item["id"] == manual_id
        )
        assert manual_after["status"] == "success"
        assert manual_after["finished_at"] is not None

        # 触发回滚：调用 deploy-image 工作流并创建 rollback 记录
        target = next(
            item for item in synced.json()["data"]["items"] if item["workflow_run_id"] == 8001
        )
        rollback = await client.post(
            f"/api/v1/ops/deployments/{target['id']}/rollback",
            headers=headers,
            json={"note": "回滚到稳定版本"},
        )
        assert rollback.status_code == 200, rollback.text
        rb = rollback.json()["data"]
        assert rb["action"] == "rollback"
        assert rb["trigger"] == "manual"
        assert rb["image_tag"] == "sha-abcdef123456"
        assert rb["note"] == "回滚到稳定版本"
        assert rb["source_record_id"] == target["id"]
        assert rb["status"] == "pending"
        assert rb["operator_username"] == "root"
        assert rb["workflow_run_id"] == 9100

        deploy_image_dispatch = [
            (path, body) for path, body in state["dispatches"] if "deploy-image.yml" in path
        ][-1]
        assert deploy_image_dispatch[1]["inputs"] == {"image_tag": "sha-abcdef123456"}

        final = await client.get("/api/v1/ops/deployments", headers=headers)
        assert final.json()["data"]["total"] == 3
        assert any(item["id"] == rb["id"] for item in final.json()["data"]["items"])

        # 非法回滚：不存在 / 非成功状态 / 无 tag
        missing = await client.post(
            "/api/v1/ops/deployments/999999/rollback", headers=headers, json={}
        )
        assert missing.status_code == 404
        pending = await client.post(
            f"/api/v1/ops/deployments/{rb['id']}/rollback", headers=headers, json={}
        )
        assert pending.status_code == 400
        async with SessionLocal() as session:
            blank = DeployRecord(
                action="deploy",
                trigger="push",
                image_tag=None,
                status="success",
                note="",
                commit_sha="abc",
            )
            session.add(blank)
            await session.commit()
            blank_id = blank.id
        no_tag = await client.post(
            f"/api/v1/ops/deployments/{blank_id}/rollback", headers=headers, json={}
        )
        assert no_tag.status_code == 400
    finally:
        app.dependency_overrides.pop(get_ops_service, None)


async def test_deploy_history_permissions_and_unconfigured_fallback(client):
    headers = await _super_headers(client)
    await create_test_user("reader", permission_codes=("ops:read",))
    reader_headers = auth_headers((await login(client, "reader"))["access_token"])
    await create_test_user("nobody")
    nobody_headers = auth_headers((await login(client, "nobody"))["access_token"])

    assert (await client.get("/api/v1/ops/deployments", headers=nobody_headers)).status_code == 403

    # 本地存在记录但未配置 GitHub 时仍可查询历史
    async with SessionLocal() as session:
        session.add(
            DeployRecord(
                action="deploy",
                trigger="manual",
                image_tag="sha-local00000001",
                status="success",
                note="本地记录",
                operator_username="root",
                commit_sha="local00000001",
            )
        )
        await session.commit()

    listing = await client.get("/api/v1/ops/deployments", headers=reader_headers)
    assert listing.status_code == 200, listing.text
    data = listing.json()["data"]
    assert data["total"] == 1
    assert data["items"][0]["image_tag"] == "sha-local00000001"
    record_id = data["items"][0]["id"]

    # 有 ops:read 但无 ops:run 不能回滚
    forbidden = await client.post(
        f"/api/v1/ops/deployments/{record_id}/rollback", headers=reader_headers, json={}
    )
    assert forbidden.status_code == 403

    # 超管未配置 GitHub 时回滚返回明确 400
    no_github = await client.post(
        f"/api/v1/ops/deployments/{record_id}/rollback", headers=headers, json={}
    )
    assert no_github.status_code == 400
    assert "配置" in no_github.json()["message"]
