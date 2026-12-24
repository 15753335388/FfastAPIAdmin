"""路由权限校验、超级管理员放行，以及非超管不能授出自身没有的权限。"""

from tests.helpers import auth_headers, create_test_user, login


async def test_permission_enforced_and_superuser_bypasses(client):
    await create_test_user("admin", is_superuser=True)
    viewer_id = await create_test_user("viewer", permission_codes=("user:list",))

    no_token = await client.get("/api/v1/users")
    assert no_token.status_code == 401

    viewer_tokens = await login(client, "viewer")
    viewer_headers = auth_headers(viewer_tokens["access_token"])

    listed = await client.get("/api/v1/users", headers=viewer_headers)
    assert listed.status_code == 200
    assert listed.json()["data"]["total"] == 2

    detail_denied = await client.get(f"/api/v1/users/{viewer_id}", headers=viewer_headers)
    assert detail_denied.status_code == 403
    assert detail_denied.json()["code"] == 40300

    create_denied = await client.post(
        "/api/v1/users",
        headers=viewer_headers,
        json={"username": "blocked_user", "password": "Password123!"},
    )
    assert create_denied.status_code == 403

    admin_tokens = await login(client, "admin")
    admin_headers = auth_headers(admin_tokens["access_token"])
    created = await client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={"username": "created_by_admin", "password": "Password123!"},
    )
    assert created.status_code == 201
    assert created.json()["data"]["username"] == "created_by_admin"


async def test_non_superuser_cannot_assign_permissions_they_do_not_own(client):
    await create_test_user("admin", is_superuser=True)
    target_id = await create_test_user("target")
    await create_test_user("manager", permission_codes=("user:update",))

    admin_tokens = await login(client, "admin")
    admin_headers = auth_headers(admin_tokens["access_token"])
    permissions = (await client.get("/api/v1/permissions", headers=admin_headers)).json()["data"]
    role_create_permission_id = next(
        item["id"] for item in permissions if item["code"] == "role:create"
    )
    power_role = await client.post(
        "/api/v1/roles",
        headers=admin_headers,
        json={
            "name": "授权角色",
            "code": "grant_role_create",
            "permission_ids": [role_create_permission_id],
        },
    )
    assert power_role.status_code == 201
    power_role_id = power_role.json()["data"]["id"]

    manager_tokens = await login(client, "manager")
    escalation = await client.patch(
        f"/api/v1/users/{target_id}",
        headers=auth_headers(manager_tokens["access_token"]),
        json={"role_ids": [power_role_id]},
    )
    assert escalation.status_code == 403
    assert escalation.json()["code"] == 40300
