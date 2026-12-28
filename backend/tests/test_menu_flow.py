"""菜单管理与动态路由后端集成测试。"""

from app.db.session import SessionLocal
from app.models.menu import Menu
from tests.helpers import auth_headers, create_test_user, login


async def _super_headers(client) -> dict[str, str]:
    await create_test_user("root", is_superuser=True)
    tokens = await login(client, "root")
    return auth_headers(tokens["access_token"])


async def _create_menu(client, headers, payload: dict) -> dict:
    response = await client.post("/api/v1/menus", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    return response.json()["data"]


def _collect_paths(nodes: list[dict]) -> set[str]:
    result: set[str] = set()
    for node in nodes:
        if node["path"]:
            result.add(node["path"])
        result |= _collect_paths(node["children"])
    return result


async def test_menu_crud_tree_and_validation(client):
    headers = await _super_headers(client)

    directory = await _create_menu(
        client,
        headers,
        {"name": "系统管理", "type": "dir", "path": "/system", "sort": 1},
    )
    menu = await _create_menu(
        client,
        headers,
        {
            "name": "系统配置",
            "type": "menu",
            "path": "/system/configs",
            "component": "configs/ConfigsView",
            "permission_code": "config:list",
            "icon": "Setting",
            "parent_id": directory["id"],
            "sort": 2,
        },
    )
    button = await _create_menu(
        client,
        headers,
        {
            "name": "创建配置",
            "type": "button",
            "permission_code": "config:create",
            "parent_id": menu["id"],
        },
    )
    assert button["path"] is None and button["component"] is None

    duplicate = await client.post(
        "/api/v1/menus",
        headers=headers,
        json={"name": "重复路径", "type": "menu", "path": "/system/configs", "component": "x/X"},
    )
    assert duplicate.status_code == 409

    invalid_cases = [
        {"name": "无路径目录", "type": "dir"},
        {"name": "无组件菜单", "type": "menu", "path": "/no_comp"},
        {"name": "目录带组件", "type": "dir", "path": "/dir_comp", "component": "x/X"},
        {"name": "无权限按钮", "type": "button"},
        {
            "name": "带路径按钮",
            "type": "button",
            "permission_code": "config:list",
            "path": "/btn_path",
        },
        {
            "name": "菜单挂在菜单下",
            "type": "menu",
            "path": "/under_menu",
            "component": "x/X",
            "parent_id": menu["id"],
        },
        {
            "name": "未知权限码",
            "type": "menu",
            "path": "/bad_perm",
            "component": "x/X",
            "permission_code": "not:exist",
        },
    ]
    for payload in invalid_cases:
        response = await client.post("/api/v1/menus", headers=headers, json=payload)
        assert response.status_code == 400, (payload, response.text)

    bad_type = await client.post(
        "/api/v1/menus", headers=headers, json={"name": "非法类型", "type": "page"}
    )
    assert bad_type.status_code == 422
    bad_path = await client.post(
        "/api/v1/menus",
        headers=headers,
        json={"name": "非法路径", "type": "dir", "path": "no_slash"},
    )
    assert bad_path.status_code == 422

    tree = await client.get("/api/v1/menus", headers=headers)
    assert tree.status_code == 200
    roots = tree.json()["data"]
    assert [node["path"] for node in roots] == ["/system"]
    assert roots[0]["children"][0]["path"] == "/system/configs"
    assert roots[0]["children"][0]["children"][0]["permission_code"] == "config:create"

    detail = await client.get(f"/api/v1/menus/{menu['id']}", headers=headers)
    assert detail.status_code == 200

    updated = await client.patch(
        f"/api/v1/menus/{menu['id']}",
        headers=headers,
        json={"name": "配置管理", "sort": 5},
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["name"] == "配置管理"

    # 成环：把目录的父级指向自己的子菜单
    cycle = await client.patch(
        f"/api/v1/menus/{directory['id']}",
        headers=headers,
        json={"parent_id": menu["id"]},
    )
    assert cycle.status_code == 400
    self_parent = await client.patch(
        f"/api/v1/menus/{directory['id']}",
        headers=headers,
        json={"parent_id": directory["id"]},
    )
    assert self_parent.status_code == 400
    # 有子节点时不能修改类型
    change_type = await client.patch(
        f"/api/v1/menus/{directory['id']}", headers=headers, json={"type": "menu"}
    )
    assert change_type.status_code == 400
    # 路径冲突
    other = await _create_menu(client, headers, {"name": "其他", "type": "dir", "path": "/other"})
    conflict = await client.patch(
        f"/api/v1/menus/{other['id']}", headers=headers, json={"path": "/system"}
    )
    assert conflict.status_code == 409

    # 删除保护
    assert (
        await client.delete(f"/api/v1/menus/{directory['id']}", headers=headers)
    ).status_code == 409
    assert (await client.delete(f"/api/v1/menus/{menu['id']}", headers=headers)).status_code == 409

    async with SessionLocal() as session:
        builtin = Menu(
            name="内置菜单",
            type="menu",
            path="/builtin",
            component="dashboard/DashboardView",
            is_builtin=True,
        )
        session.add(builtin)
        await session.commit()
        builtin_id = builtin.id
    assert (await client.delete(f"/api/v1/menus/{builtin_id}", headers=headers)).status_code == 409
    assert (
        await client.patch(
            f"/api/v1/menus/{builtin_id}", headers=headers, json={"name": "内置菜单（改）"}
        )
    ).status_code == 200

    assert (
        await client.delete(f"/api/v1/menus/{button['id']}", headers=headers)
    ).status_code == 200
    assert (await client.delete(f"/api/v1/menus/{menu['id']}", headers=headers)).status_code == 200
    assert (
        await client.delete(f"/api/v1/menus/{directory['id']}", headers=headers)
    ).status_code == 200


async def test_my_menus_permission_filtering(client):
    headers = await _super_headers(client)

    directory = await _create_menu(
        client, headers, {"name": "系统管理", "type": "dir", "path": "/sys"}
    )
    configs_menu = await _create_menu(
        client,
        headers,
        {
            "name": "系统配置",
            "type": "menu",
            "path": "/sys/configs",
            "component": "configs/ConfigsView",
            "permission_code": "config:list",
            "parent_id": directory["id"],
        },
    )
    dicts_menu = await _create_menu(
        client,
        headers,
        {
            "name": "数据字典",
            "type": "menu",
            "path": "/sys/dicts",
            "component": "dicts/DictsView",
            "permission_code": "dict:list",
            "parent_id": directory["id"],
        },
    )
    create_button = await _create_menu(
        client,
        headers,
        {
            "name": "创建配置",
            "type": "button",
            "permission_code": "config:create",
            "parent_id": configs_menu["id"],
        },
    )
    delete_button = await _create_menu(
        client,
        headers,
        {
            "name": "删除配置",
            "type": "button",
            "permission_code": "config:delete",
            "parent_id": configs_menu["id"],
        },
    )
    public_menu = await _create_menu(
        client,
        headers,
        {
            "name": "公开页面",
            "type": "menu",
            "path": "/public",
            "component": "dashboard/DashboardView",
        },
    )
    disabled_menu = await _create_menu(
        client,
        headers,
        {
            "name": "停用页面",
            "type": "menu",
            "path": "/disabled",
            "component": "dashboard/DashboardView",
            "is_enabled": False,
        },
    )
    await _create_menu(client, headers, {"name": "空目录", "type": "dir", "path": "/empty"})

    super_tree = (await client.get("/api/v1/menus/my", headers=headers)).json()["data"]
    super_paths = _collect_paths(super_tree)
    assert {"/sys", "/sys/configs", "/sys/dicts", "/public"} <= super_paths
    assert "/disabled" not in super_paths
    assert "/empty" not in super_paths

    # 仅 config:list：只能看到系统配置菜单，按钮无权限不返回
    await create_test_user("config_viewer", permission_codes=("config:list",))
    viewer_headers = auth_headers((await login(client, "config_viewer"))["access_token"])
    viewer_tree = (await client.get("/api/v1/menus/my", headers=viewer_headers)).json()["data"]
    viewer_paths = _collect_paths(viewer_tree)
    assert viewer_paths == {"/sys", "/sys/configs", "/public"}
    sys_dir = next(node for node in viewer_tree if node["path"] == "/sys")
    config_node = sys_dir["children"][0]
    assert config_node["children"] == []

    # 同时拥有 config:create 时只返回对应按钮
    await create_test_user(
        "config_creator",
        permission_codes=("config:list", "config:create"),
    )
    creator_headers = auth_headers((await login(client, "config_creator"))["access_token"])
    creator_tree = (await client.get("/api/v1/menus/my", headers=creator_headers)).json()["data"]
    creator_configs = next(
        node for node in next(n for n in creator_tree if n["path"] == "/sys")["children"]
    )
    assert [btn["permission_code"] for btn in creator_configs["children"]] == ["config:create"]

    # 停用目录后其下菜单整体隐藏
    await client.patch(
        f"/api/v1/menus/{directory['id']}", headers=headers, json={"is_enabled": False}
    )
    super_after = (await client.get("/api/v1/menus/my", headers=headers)).json()["data"]
    assert "/sys" not in _collect_paths(super_after)
    viewer_after = (await client.get("/api/v1/menus/my", headers=viewer_headers)).json()["data"]
    assert "/sys" not in _collect_paths(viewer_after)

    # 清理未使用的变量引用
    assert dicts_menu and public_menu and disabled_menu
    assert create_button["id"] and delete_button["id"]


async def test_menu_permissions(client):
    await create_test_user("root", is_superuser=True)
    root_headers = auth_headers((await login(client, "root"))["access_token"])
    await create_test_user("menu_viewer", permission_codes=("menu:list",))
    viewer_headers = auth_headers((await login(client, "menu_viewer"))["access_token"])

    assert (await client.get("/api/v1/menus", headers=viewer_headers)).status_code == 200
    denied = await client.post(
        "/api/v1/menus",
        headers=viewer_headers,
        json={"name": "无权创建", "type": "dir", "path": "/no_perm"},
    )
    assert denied.status_code == 403
    assert (await client.get("/api/v1/menus")).status_code == 401
    assert (await client.get("/api/v1/menus/my")).status_code == 401
    assert (await client.get("/api/v1/menus/my", headers=viewer_headers)).status_code == 200
    assert (await client.get("/api/v1/menus", headers=root_headers)).status_code == 200
