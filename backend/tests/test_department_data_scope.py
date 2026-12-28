"""组织架构与数据权限集成测试。"""

from app.db.session import SessionLocal
from app.models.role import Role
from tests.helpers import auth_headers, create_test_user, login


async def _super_headers(client) -> dict[str, str]:
    await create_test_user("root", is_superuser=True)
    tokens = await login(client, "root")
    return auth_headers(tokens["access_token"])


async def _create_dept(
    client,
    headers: dict[str, str],
    *,
    name: str,
    code: str,
    parent_id: int | None = None,
    sort: int = 0,
) -> dict:
    response = await client.post(
        "/api/v1/departments",
        headers=headers,
        json={"name": name, "code": code, "parent_id": parent_id, "sort": sort},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


async def test_department_crud_tree_and_protection(client):
    headers = await _super_headers(client)

    root_a = await _create_dept(client, headers, name="总公司", code="hq", sort=1)
    dept_b = await _create_dept(
        client, headers, name="研发中心", code="rd", parent_id=root_a["id"], sort=2
    )
    dept_c = await _create_dept(
        client, headers, name="后端组", code="rd_backend", parent_id=dept_b["id"], sort=1
    )
    root_d = await _create_dept(client, headers, name="独立公司", code="independent", sort=2)

    duplicate = await client.post(
        "/api/v1/departments", headers=headers, json={"name": "重复", "code": "hq"}
    )
    assert duplicate.status_code == 409
    invalid_parent = await client.post(
        "/api/v1/departments",
        headers=headers,
        json={"name": "无效父级", "code": "bad_parent", "parent_id": 999999},
    )
    assert invalid_parent.status_code == 400
    invalid_code = await client.post(
        "/api/v1/departments", headers=headers, json={"name": "非法", "code": "1bad code"}
    )
    assert invalid_code.status_code == 422

    tree = await client.get("/api/v1/departments", headers=headers)
    assert tree.status_code == 200
    roots = tree.json()["data"]
    assert [node["code"] for node in roots] == ["hq", "independent"]
    assert roots[0]["children"][0]["code"] == "rd"
    assert roots[0]["children"][0]["children"][0]["code"] == "rd_backend"

    # options 任意登录用户可读，扁平返回启用部门
    await create_test_user("plain")
    plain_headers = auth_headers((await login(client, "plain"))["access_token"])
    options = await client.get("/api/v1/departments/options", headers=plain_headers)
    assert options.status_code == 200
    assert len(options.json()["data"]) == 4
    assert (await client.get("/api/v1/departments/options")).status_code == 401

    detail = await client.get(f"/api/v1/departments/{dept_b['id']}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["data"]["name"] == "研发中心"

    # 父级成环：把 A 的父级设为自己的后代 C
    cycle = await client.patch(
        f"/api/v1/departments/{root_a['id']}",
        headers=headers,
        json={"parent_id": dept_c["id"]},
    )
    assert cycle.status_code == 400
    self_parent = await client.patch(
        f"/api/v1/departments/{root_a['id']}",
        headers=headers,
        json={"parent_id": root_a["id"]},
    )
    assert self_parent.status_code == 400

    updated = await client.patch(
        f"/api/v1/departments/{root_d['id']}",
        headers=headers,
        json={"name": "独立事业部", "parent_id": root_a["id"]},
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["parent_id"] == root_a["id"]
    # 显式传 null 移回顶级
    moved_root = await client.patch(
        f"/api/v1/departments/{root_d['id']}",
        headers=headers,
        json={"parent_id": None},
    )
    assert moved_root.status_code == 200
    assert moved_root.json()["data"]["parent_id"] is None

    # 存在下级时不可删除
    assert (
        await client.delete(f"/api/v1/departments/{root_a['id']}", headers=headers)
    ).status_code == 409
    # 存在用户时不可删除
    async with SessionLocal() as session:
        from app.models.user import User

        user = User(
            username="dept_member",
            hashed_password="x",
            dept_id=root_d["id"],
            is_active=True,
        )
        session.add(user)
        await session.commit()
    assert (
        await client.delete(f"/api/v1/departments/{root_d['id']}", headers=headers)
    ).status_code == 409

    # 叶子部门可删除
    assert (
        await client.delete(f"/api/v1/departments/{dept_c['id']}", headers=headers)
    ).status_code == 200
    assert (
        await client.get(f"/api/v1/departments/{dept_c['id']}", headers=headers)
    ).status_code == 404


async def test_department_permissions(client):
    await create_test_user("root", is_superuser=True)
    root_headers = auth_headers((await login(client, "root"))["access_token"])
    await create_test_user("dept_viewer", permission_codes=("department:list",))
    viewer_headers = auth_headers((await login(client, "dept_viewer"))["access_token"])

    assert (await client.get("/api/v1/departments", headers=viewer_headers)).status_code == 200
    denied = await client.post(
        "/api/v1/departments",
        headers=viewer_headers,
        json={"name": "无权创建", "code": "no_perm"},
    )
    assert denied.status_code == 403
    assert (await client.get("/api/v1/departments")).status_code == 401
    assert (await client.get("/api/v1/departments", headers=root_headers)).status_code == 200


async def test_role_data_scope_and_user_department(client):
    headers = await _super_headers(client)
    dept_a = await _create_dept(client, headers, name="部门A", code="dept_a")
    dept_b = await _create_dept(client, headers, name="部门B", code="dept_b")

    # 角色默认数据权限为 self，可创建为 dept
    default_role = await client.post(
        "/api/v1/roles",
        headers=headers,
        json={"name": "默认角色", "code": "default_role"},
    )
    assert default_role.status_code == 201
    assert default_role.json()["data"]["data_scope"] == "self"

    dept_role = await client.post(
        "/api/v1/roles",
        headers=headers,
        json={"name": "部门角色", "code": "dept_role", "data_scope": "dept"},
    )
    assert dept_role.status_code == 201
    assert dept_role.json()["data"]["data_scope"] == "dept"
    role_id = dept_role.json()["data"]["id"]

    updated_role = await client.patch(
        f"/api/v1/roles/{role_id}", headers=headers, json={"data_scope": "dept_and_children"}
    )
    assert updated_role.status_code == 200
    assert updated_role.json()["data"]["data_scope"] == "dept_and_children"

    invalid_scope = await client.post(
        "/api/v1/roles",
        headers=headers,
        json={"name": "非法范围", "code": "bad_scope", "data_scope": "custom"},
    )
    assert invalid_scope.status_code == 422

    # 内置角色数据权限必须保持 all
    async with SessionLocal() as session:
        builtin = Role(
            name="内置角色",
            code="builtin_role",
            is_builtin=True,
            data_scope="all",
        )
        session.add(builtin)
        await session.commit()
        builtin_id = builtin.id
    builtin_update = await client.patch(
        f"/api/v1/roles/{builtin_id}", headers=headers, json={"data_scope": "self"}
    )
    assert builtin_update.status_code == 400

    # 非超管不能设置超出自身范围的数据权限
    await create_test_user(
        "role_operator",
        permission_codes=("role:create",),
        data_scope="self",
    )
    operator_headers = auth_headers((await login(client, "role_operator"))["access_token"])
    escalate = await client.post(
        "/api/v1/roles",
        headers=operator_headers,
        json={"name": "越权范围", "code": "escalate_scope", "data_scope": "all"},
    )
    assert escalate.status_code == 403

    # 用户绑定部门
    created = await client.post(
        "/api/v1/users",
        headers=headers,
        json={
            "username": "dept_user",
            "password": "Password123!",
            "dept_id": dept_b["id"],
        },
    )
    assert created.status_code == 201, created.text
    user_data = created.json()["data"]
    assert user_data["dept_id"] == dept_b["id"]
    assert user_data["department"] == {"id": dept_b["id"], "name": "部门B"}

    invalid_dept = await client.post(
        "/api/v1/users",
        headers=headers,
        json={"username": "bad_dept_user", "password": "Password123!", "dept_id": 999999},
    )
    assert invalid_dept.status_code == 400

    cleared = await client.patch(
        f"/api/v1/users/{user_data['id']}",
        headers=headers,
        json={"dept_id": None},
    )
    assert cleared.status_code == 200
    assert cleared.json()["data"]["dept_id"] is None
    assert cleared.json()["data"]["department"] is None

    moved = await client.patch(
        f"/api/v1/users/{user_data['id']}",
        headers=headers,
        json={"dept_id": dept_a["id"]},
    )
    assert moved.status_code == 200
    assert moved.json()["data"]["department"]["name"] == "部门A"


async def test_user_data_scope_filtering_and_operations(client):
    headers = await _super_headers(client)
    dept_a = await _create_dept(client, headers, name="总部", code="scope_a")
    dept_b = await _create_dept(
        client, headers, name="研发部", code="scope_b", parent_id=dept_a["id"]
    )
    dept_c = await _create_dept(
        client, headers, name="后端组", code="scope_c", parent_id=dept_b["id"]
    )
    dept_d = await _create_dept(client, headers, name="外部公司", code="scope_d")

    perms = ("user:list", "user:read", "user:update", "user:create")
    self_id = await create_test_user(
        "u_self", permission_codes=perms, data_scope="self", dept_id=dept_b["id"]
    )
    dept_id = await create_test_user(
        "u_dept", permission_codes=perms, data_scope="dept", dept_id=dept_b["id"]
    )
    await create_test_user(
        "u_children",
        permission_codes=perms,
        data_scope="dept_and_children",
        dept_id=dept_b["id"],
    )
    all_id = await create_test_user(
        "u_all", permission_codes=perms, data_scope="all", dept_id=dept_d["id"]
    )
    target_a = await create_test_user("t_a", dept_id=dept_a["id"])
    target_b = await create_test_user("t_b", dept_id=dept_b["id"])
    target_c = await create_test_user("t_c", dept_id=dept_c["id"])
    target_d = await create_test_user("t_d", dept_id=dept_d["id"])

    async def headers_for(username: str) -> dict[str, str]:
        return auth_headers((await login(client, username))["access_token"])

    async def visible_usernames(actor_headers: dict[str, str]) -> set[str]:
        response = await client.get(
            "/api/v1/users", headers=actor_headers, params={"page_size": 100}
        )
        assert response.status_code == 200, response.text
        data = response.json()["data"]
        assert data["total"] == len(data["items"])
        return {item["username"] for item in data["items"]}

    self_headers = await headers_for("u_self")
    dept_headers = await headers_for("u_dept")
    children_headers = await headers_for("u_children")
    all_headers = await headers_for("u_all")

    assert await visible_usernames(self_headers) == {"u_self"}
    dept_visible = await visible_usernames(dept_headers)
    assert dept_visible == {"u_self", "u_dept", "u_children", "t_b"}
    children_visible = await visible_usernames(children_headers)
    assert children_visible == {"u_self", "u_dept", "u_children", "t_b", "t_c"}
    all_visible = await visible_usernames(all_headers)
    assert {"u_self", "u_dept", "u_children", "u_all", "t_a", "t_b", "t_c", "t_d"} <= all_visible
    # 超管不受数据范围限制
    super_visible = await visible_usernames(headers)
    assert {"t_a", "t_b", "t_c", "t_d", "u_self"} <= super_visible

    # 详情访问越界返回 403
    assert (await client.get(f"/api/v1/users/{target_b}", headers=dept_headers)).status_code == 200
    assert (await client.get(f"/api/v1/users/{target_c}", headers=dept_headers)).status_code == 403
    assert (
        await client.get(f"/api/v1/users/{target_c}", headers=children_headers)
    ).status_code == 200
    assert (
        await client.get(f"/api/v1/users/{target_d}", headers=children_headers)
    ).status_code == 403
    assert (await client.get(f"/api/v1/users/{self_id}", headers=self_headers)).status_code == 200
    assert (await client.get(f"/api/v1/users/{target_b}", headers=self_headers)).status_code == 403
    assert (await client.get(f"/api/v1/users/{target_d}", headers=headers)).status_code == 200

    # 编辑越界用户返回 403，范围内可编辑
    assert (
        await client.patch(
            f"/api/v1/users/{target_c}", headers=dept_headers, json={"nickname": "越权"}
        )
    ).status_code == 403
    assert (
        await client.patch(
            f"/api/v1/users/{target_b}", headers=dept_headers, json={"nickname": "部门内"}
        )
    ).status_code == 200

    # 创建用户只能分配到数据范围内的部门
    in_scope = await client.post(
        "/api/v1/users",
        headers=dept_headers,
        json={"username": "new_in_b", "password": "Password123!", "dept_id": dept_b["id"]},
    )
    assert in_scope.status_code == 201, in_scope.text
    out_of_scope = await client.post(
        "/api/v1/users",
        headers=dept_headers,
        json={"username": "new_in_c", "password": "Password123!", "dept_id": dept_c["id"]},
    )
    assert out_of_scope.status_code == 403
    no_dept = await client.post(
        "/api/v1/users",
        headers=dept_headers,
        json={"username": "new_no_dept", "password": "Password123!"},
    )
    assert no_dept.status_code == 403
    children_c = await client.post(
        "/api/v1/users",
        headers=children_headers,
        json={"username": "new_in_c2", "password": "Password123!", "dept_id": dept_c["id"]},
    )
    assert children_c.status_code == 201, children_c.text
    children_d = await client.post(
        "/api/v1/users",
        headers=children_headers,
        json={"username": "new_in_d", "password": "Password123!", "dept_id": dept_d["id"]},
    )
    assert children_d.status_code == 403

    assert all_id and dept_id and target_a
