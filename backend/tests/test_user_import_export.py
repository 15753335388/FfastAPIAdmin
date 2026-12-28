"""用户 Excel 导入导出集成测试：导出、模板、导入成功/失败与权限边界。"""

from io import BytesIO

from openpyxl import load_workbook

from app.utils.excel import XLSX_CONTENT_TYPE, SheetSpec, build_workbook
from tests.helpers import auth_headers, create_test_user, login

IMPORT_HEADERS = ("用户名", "初始密码", "昵称", "邮箱", "部门编码", "角色编码")


async def _super_headers(client) -> dict[str, str]:
    await create_test_user("root", is_superuser=True)
    return auth_headers((await login(client, "root"))["access_token"])


async def _create_dept(client, headers, *, name: str, code: str) -> dict:
    response = await client.post(
        "/api/v1/departments", headers=headers, json={"name": name, "code": code}
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


async def _permission_ids(client, headers) -> dict[str, int]:
    response = await client.get("/api/v1/permissions", headers=headers)
    assert response.status_code == 200, response.text
    return {item["code"]: item["id"] for item in response.json()["data"]}


async def _create_role(
    client, headers, *, name: str, code: str, permission_ids: list[int], data_scope: str = "all"
) -> dict:
    response = await client.post(
        "/api/v1/roles",
        headers=headers,
        json={
            "name": name,
            "code": code,
            "permission_ids": permission_ids,
            "data_scope": data_scope,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


async def _import(client, headers, rows, *, headers_row=IMPORT_HEADERS, filename="users.xlsx"):
    content = build_workbook([SheetSpec(title="导入数据", headers=headers_row, rows=rows)])
    return await client.post(
        "/api/v1/users/import",
        headers=headers,
        files={"file": (filename, content, XLSX_CONTENT_TYPE)},
    )


async def test_export_template_and_import_flow(client):
    headers = await _super_headers(client)
    dept = await _create_dept(client, headers, name="研发中心", code="rd")
    role = await _create_role(client, headers, name="访客", code="viewer", permission_ids=[])

    for payload in (
        {
            "username": "alice",
            "password": "Password123!",
            "nickname": "爱丽丝",
            "email": "alice@example.com",
            "dept_id": dept["id"],
            "role_ids": [role["id"]],
        },
        {
            "username": "bob",
            "password": "Password123!",
            # 以 = 开头的内容导出后必须是文本单元格，不能被 Excel 当公式执行
            "nickname": "=SUM(A1:A2)",
        },
    ):
        created = await client.post("/api/v1/users", headers=headers, json=payload)
        assert created.status_code == 201, created.text

    export_response = await client.get("/api/v1/users/export", headers=headers)
    assert export_response.status_code == 200, export_response.text
    assert export_response.headers["content-type"] == XLSX_CONTENT_TYPE
    assert "attachment" in export_response.headers["content-disposition"]
    assert "users-" in export_response.headers["content-disposition"]

    workbook = load_workbook(BytesIO(export_response.content))
    sheet = workbook.worksheets[0]
    rows = list(sheet.iter_rows(values_only=True))
    assert rows[0][0] == "用户名"
    assert rows[0][5] == "角色编码"
    by_username = {row[0]: row for row in rows[1:]}
    assert by_username["alice"][3] == "rd"
    assert by_username["alice"][4] == "研发中心"
    assert by_username["alice"][5] == "viewer"
    assert by_username["alice"][7] == "启用"
    assert by_username["bob"][1] == "=SUM(A1:A2)"
    bob_nickname_cell = sheet.cell(row=rows.index(by_username["bob"]) + 1, column=2)
    assert bob_nickname_cell.data_type == "s"

    filtered = await client.get(
        "/api/v1/users/export", headers=headers, params={"keyword": "alice"}
    )
    filtered_rows = list(
        load_workbook(BytesIO(filtered.content)).worksheets[0].iter_rows(values_only=True)
    )
    assert [row[0] for row in filtered_rows[1:]] == ["alice"]

    template_response = await client.get("/api/v1/users/import-template", headers=headers)
    assert template_response.status_code == 200, template_response.text
    assert template_response.headers["content-type"] == XLSX_CONTENT_TYPE
    assert "user-import-template.xlsx" in template_response.headers["content-disposition"]
    template = load_workbook(BytesIO(template_response.content))
    assert template.sheetnames == ["导入数据", "填写说明"]
    assert list(template["导入数据"].iter_rows(values_only=True))[0] == IMPORT_HEADERS

    import_response = await _import(
        client,
        headers,
        [
            ("carol", "CarolPass123!", "卡罗尔", "carol@example.com", "rd", "viewer"),
            ("dave", "DavePass123!", "戴夫", None, None, None),
        ],
    )
    assert import_response.status_code == 200, import_response.text
    body = import_response.json()
    assert body["code"] == 0
    assert body["data"] == {"total_rows": 2, "created": 2, "errors": []}

    carol = (await client.get("/api/v1/users", headers=headers, params={"keyword": "carol"})).json()
    assert carol["data"]["total"] == 1
    carol_item = carol["data"]["items"][0]
    assert carol_item["department"]["name"] == "研发中心"
    assert [item["code"] for item in carol_item["roles"]] == ["viewer"]
    assert carol_item["must_change_password"] is True

    carol_tokens = await login(client, "carol", "CarolPass123!")
    assert carol_tokens["must_change_password"] is True


async def test_import_validation_errors_are_all_or_nothing(client):
    headers = await _super_headers(client)
    await _create_dept(client, headers, name="研发中心", code="rd")
    await _create_role(client, headers, name="访客", code="viewer", permission_ids=[])
    existing = await client.post(
        "/api/v1/users",
        headers=headers,
        json={
            "username": "exists",
            "password": "Password123!",
            "email": "existing@example.com",
        },
    )
    assert existing.status_code == 201

    response = await _import(
        client,
        headers,
        [
            ("1bad", "weak", None, None, None, None),
            ("exists", "Password123!", None, None, None, None),
            ("new1", "Password123!", None, "existing@example.com", None, None),
            ("new2", "Password123!", None, None, "no_such_dept", None),
            ("new3", "Password123!", None, None, None, "no_such_role"),
            ("new2", "Password123!", None, None, None, None),
        ],
    )
    assert response.status_code == 422, response.text
    body = response.json()
    assert body["code"] == 42200
    assert body["data"]["created"] == 0
    assert body["data"]["total_rows"] == 6

    errors = body["data"]["row_errors"]
    assert any(
        item["row"] == 2 and item["field"] == "用户名" and "pattern" in item["message"]
        for item in errors
    )
    assert any(item["row"] == 2 and item["field"] == "初始密码" for item in errors)
    assert {"row": 3, "field": "用户名", "message": "用户名已存在"} in errors
    assert {"row": 4, "field": "邮箱", "message": "邮箱已被使用"} in errors
    assert {"row": 5, "field": "部门编码", "message": "部门编码不存在：no_such_dept"} in errors
    assert {"row": 6, "field": "角色编码", "message": "角色编码不存在：no_such_role"} in errors
    assert {"row": 7, "field": "用户名", "message": "文件内用户名重复"} in errors

    listing = await client.get("/api/v1/users", headers=headers)
    assert listing.json()["data"]["total"] == 2  # root + exists，导入失败未落库


async def test_export_respects_data_scope_and_import_rejects_out_of_scope(client):
    headers = await _super_headers(client)
    dept_a = await _create_dept(client, headers, name="A 部", code="dept_a")
    dept_b = await _create_dept(client, headers, name="B 部", code="dept_b")
    perms = await _permission_ids(client, headers)
    # scoped 绑定 data_scope=dept 的角色（角色编码 role_scoped），只能操作 dept_a 范围内的数据
    await create_test_user(
        "scoped",
        permission_codes=("user:export", "user:import", "user:list"),
        data_scope="dept",
        dept_id=dept_a["id"],
    )
    for name, dept in (("in_a", dept_a), ("in_b", dept_b)):
        created = await client.post(
            "/api/v1/users",
            headers=headers,
            json={"username": name, "password": "Password123!", "dept_id": dept["id"]},
        )
        assert created.status_code == 201

    scoped_tokens = await login(client, "scoped", "Password123!")
    scoped_headers = auth_headers(scoped_tokens["access_token"])
    exported = await client.get("/api/v1/users/export", headers=scoped_headers)
    assert exported.status_code == 200, exported.text
    rows = list(load_workbook(BytesIO(exported.content)).worksheets[0].iter_rows(values_only=True))
    usernames = {row[0] for row in rows[1:]}
    assert "in_a" in usernames
    assert "in_b" not in usernames
    assert "root" not in usernames

    rejected = await _import(
        client,
        scoped_headers,
        [("new_b", "Password123!", None, None, "dept_b", None)],
    )
    assert rejected.status_code == 422, rejected.text
    errors = rejected.json()["data"]["row_errors"]
    assert errors == [{"row": 2, "field": "部门编码", "message": "当前数据权限不允许操作该部门"}]

    # 角色权限超出操作者覆盖：scoped 没有 user:delete，不能导入绑定含 user:delete 的角色
    power_role = await _create_role(
        client,
        headers,
        name="高权限",
        code="power_role",
        permission_ids=[perms["user:delete"]],
        data_scope="all",
    )
    assert power_role["id"]
    escalated = await _import(
        client,
        scoped_headers,
        [("new_power", "Password123!", None, None, "dept_a", "power_role")],
    )
    assert escalated.status_code == 422, escalated.text
    assert any(
        item["row"] == 2 and item["field"] == "角色编码" and "不具备的权限" in item["message"]
        for item in escalated.json()["data"]["row_errors"]
    )

    imported = await _import(
        client,
        scoped_headers,
        [("new_a", "Password123!", None, None, "dept_a", "role_scoped")],
    )
    assert imported.status_code == 200, imported.text
    assert imported.json()["data"]["created"] == 1


async def test_import_export_permissions_and_file_errors(client):
    headers = await _super_headers(client)
    await create_test_user("plain")
    plain_headers = auth_headers((await login(client, "plain"))["access_token"])

    assert (await client.get("/api/v1/users/export", headers=plain_headers)).status_code == 403
    assert (
        await client.get("/api/v1/users/import-template", headers=plain_headers)
    ).status_code == 403
    forbidden = await _import(client, plain_headers, [("x_user", "Password123!")])
    assert forbidden.status_code == 403

    wrong_suffix = await _import(
        client, headers, [("x_user", "Password123!")], filename="users.csv"
    )
    assert wrong_suffix.status_code == 415
    assert wrong_suffix.json()["code"] == 41500

    broken = await client.post(
        "/api/v1/users/import",
        headers=headers,
        files={"file": ("users.xlsx", b"not a real xlsx", XLSX_CONTENT_TYPE)},
    )
    assert broken.status_code == 400

    empty = await client.post(
        "/api/v1/users/import",
        headers=headers,
        files={"file": ("users.xlsx", b"", XLSX_CONTENT_TYPE)},
    )
    assert empty.status_code == 400

    missing_header = await _import(client, headers, [("x_user",)], headers_row=("用户名", "昵称"))
    assert missing_header.status_code == 400
    assert "初始密码" in missing_header.json()["message"]

    no_rows = await _import(client, headers, [])
    assert no_rows.status_code == 400

    header_only = build_workbook([SheetSpec(title="导入数据", headers=IMPORT_HEADERS)])
    header_only_resp = await client.post(
        "/api/v1/users/import",
        headers=headers,
        files={"file": ("users.xlsx", header_only, XLSX_CONTENT_TYPE)},
    )
    assert header_only_resp.status_code == 400

    too_many = [(f"user{index}", "Password123!") for index in range(1001)]
    limit_response = await _import(client, headers, too_many)
    assert limit_response.status_code == 400
    assert "上限" in limit_response.json()["message"]

    # 自定义列宽/顺序：表头乱序也能按名称映射
    reordered = await _import(
        client,
        headers,
        [("Password123!", "reordered_user", None, None, None, None)],
        headers_row=("初始密码", "用户名", "昵称", "邮箱", "部门编码", "角色编码"),
    )
    assert reordered.status_code == 200, reordered.text
    assert reordered.json()["data"]["created"] == 1
