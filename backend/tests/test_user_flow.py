"""用户-角色-权限全链路：创建、分配、鉴权、分页、重置密码、占用保护与删除。"""

from tests.helpers import auth_headers, create_test_user, login


async def test_user_role_and_permission_management_flow(client):
    await create_test_user("admin", is_superuser=True)
    admin_tokens = await login(client, "admin")
    headers = auth_headers(admin_tokens["access_token"])

    permissions = (await client.get("/api/v1/permissions", headers=headers)).json()["data"]
    assert len(permissions) == 48
    user_list_permission_id = next(
        item["id"] for item in permissions if item["code"] == "user:list"
    )

    role_response = await client.post(
        "/api/v1/roles",
        headers=headers,
        json={
            "name": "用户管理员",
            "code": "user_manager",
            "description": "可以查看用户",
            "permission_ids": [user_list_permission_id],
        },
    )
    assert role_response.status_code == 201
    role = role_response.json()["data"]
    assert [item["code"] for item in role["permissions"]] == ["user:list"]

    create_response = await client.post(
        "/api/v1/users",
        headers=headers,
        json={
            "username": "alice",
            "password": "Password123!",
            "nickname": "爱丽丝",
            "email": "alice@example.com",
            "role_ids": [role["id"]],
        },
    )
    assert create_response.status_code == 201
    alice = create_response.json()["data"]
    assert alice["roles"][0]["code"] == "user_manager"
    assert alice["permissions"] == ["user:list"]
    assert "hashed_password" not in alice

    alice_tokens = await login(client, "alice")
    assert alice_tokens["must_change_password"] is True
    alice_headers = auth_headers(alice_tokens["access_token"])
    # 首次登录必须先修改初始密码，改密后需用新密码重新登录
    blocked = await client.get("/api/v1/users", headers=alice_headers)
    assert blocked.status_code == 403
    assert blocked.json()["code"] == 40302
    changed = await client.post(
        "/api/v1/auth/change-password",
        headers=alice_headers,
        json={"old_password": "Password123!", "new_password": "AlicePass456!"},
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["data"] is None
    assert (await client.get("/api/v1/users", headers=alice_headers)).status_code == 401
    alice_tokens = await login(client, "alice", "AlicePass456!")
    alice_headers = auth_headers(alice_tokens["access_token"])
    assert (await client.get("/api/v1/users", headers=alice_headers)).status_code == 200
    assert (await client.get("/api/v1/roles", headers=alice_headers)).status_code == 403

    filtered = await client.get(
        "/api/v1/users",
        headers=headers,
        params={"keyword": "alice", "page": 1, "page_size": 10},
    )
    assert filtered.status_code == 200
    page_data = filtered.json()["data"]
    assert page_data["total"] == 1
    assert page_data["page"] == 1
    assert [item["username"] for item in page_data["items"]] == ["alice"]

    updated = await client.patch(
        f"/api/v1/users/{alice['id']}",
        headers=headers,
        json={"nickname": "Alice"},
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["nickname"] == "Alice"
    assert updated.json()["data"]["roles"][0]["code"] == "user_manager"

    # 角色仍分配给用户时不可删除
    role_in_use = await client.delete(f"/api/v1/roles/{role['id']}", headers=headers)
    assert role_in_use.status_code == 409

    reset = await client.post(
        f"/api/v1/users/{alice['id']}/reset-password",
        headers=headers,
        json={"new_password": "NewPassword456!"},
    )
    assert reset.status_code == 200
    old_password_login = await client.post(
        "/api/v1/auth/login", json={"username": "alice", "password": "Password123!"}
    )
    assert old_password_login.status_code == 401
    await login(client, "alice", "NewPassword456!")

    deleted = await client.delete(f"/api/v1/users/{alice['id']}", headers=headers)
    assert deleted.status_code == 200
    missing = await client.get(f"/api/v1/users/{alice['id']}", headers=headers)
    assert missing.status_code == 404

    role_deleted = await client.delete(f"/api/v1/roles/{role['id']}", headers=headers)
    assert role_deleted.status_code == 200
