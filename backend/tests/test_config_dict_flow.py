"""系统配置与数据字典集成测试。"""

from sqlalchemy import func, select

from app.db.session import SessionLocal
from app.models.config import SystemConfig
from app.models.dict import DictItem
from tests.helpers import auth_headers, create_test_user, login


async def _super_headers(client) -> dict[str, str]:
    await create_test_user("root", is_superuser=True)
    tokens = await login(client, "root")
    return auth_headers(tokens["access_token"])


async def test_config_crud_validation_and_public(client):
    headers = await _super_headers(client)

    created = await client.post(
        "/api/v1/configs",
        headers=headers,
        json={
            "key": "feature.flag",
            "name": "功能开关",
            "value": "true",
            "value_type": "boolean",
            "group_name": "feature",
            "description": "是否开启新功能",
            "is_public": True,
        },
    )
    assert created.status_code == 201, created.text
    config = created.json()["data"]
    assert config["key"] == "feature.flag"
    assert config["value"] == "true"
    assert config["is_builtin"] is False

    duplicate = await client.post(
        "/api/v1/configs",
        headers=headers,
        json={"key": "feature.flag", "name": "重复", "value": "x"},
    )
    assert duplicate.status_code == 409

    invalid_key = await client.post(
        "/api/v1/configs",
        headers=headers,
        json={"key": "Bad Key!", "name": "非法", "value": "x"},
    )
    assert invalid_key.status_code == 422

    for value_type, bad_value in (
        ("number", "abc"),
        ("boolean", "yes"),
        ("json", "{bad"),
    ):
        invalid_value = await client.post(
            "/api/v1/configs",
            headers=headers,
            json={
                "key": f"bad.{value_type}",
                "name": "非法值",
                "value": bad_value,
                "value_type": value_type,
            },
        )
        assert invalid_value.status_code == 400, (value_type, invalid_value.text)

    private = await client.post(
        "/api/v1/configs",
        headers=headers,
        json={
            "key": "internal.limit",
            "name": "内部限额",
            "value": "10",
            "value_type": "number",
            "group_name": "internal",
        },
    )
    assert private.status_code == 201
    private_id = private.json()["data"]["id"]

    listed = await client.get(
        "/api/v1/configs", headers=headers, params={"keyword": "feature", "group_name": "feature"}
    )
    assert listed.status_code == 200
    assert listed.json()["data"]["total"] == 1
    assert listed.json()["data"]["items"][0]["key"] == "feature.flag"

    detail = await client.get(f"/api/v1/configs/{config['id']}", headers=headers)
    assert detail.status_code == 200

    updated = await client.patch(
        f"/api/v1/configs/{config['id']}",
        headers=headers,
        json={"value": "false", "name": "功能开关（已调整）"},
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["value"] == "false"
    assert updated.json()["data"]["name"] == "功能开关（已调整）"

    bad_update = await client.patch(
        f"/api/v1/configs/{config['id']}",
        headers=headers,
        json={"value": "not-a-bool"},
    )
    assert bad_update.status_code == 400

    # 公开配置：任意登录用户可读，且只包含 is_public=true 的项
    await create_test_user("plain_user")
    plain_headers = auth_headers((await login(client, "plain_user"))["access_token"])
    public = await client.get("/api/v1/configs/public", headers=plain_headers)
    assert public.status_code == 200
    assert public.json()["data"]["feature.flag"] == "false"
    assert "internal.limit" not in public.json()["data"]
    assert (await client.get("/api/v1/configs/public")).status_code == 401

    # 内置配置可改值但不可删除
    async with SessionLocal() as session:
        session.add(
            SystemConfig(
                key="site.name",
                name="站点名称",
                value="FastAPI Admin",
                value_type="string",
                group_name="site",
                is_builtin=True,
                is_public=True,
            )
        )
        await session.commit()
    listed_site = await client.get("/api/v1/configs", headers=headers, params={"keyword": "site"})
    builtin = listed_site.json()["data"]["items"][0]
    assert builtin["is_builtin"] is True
    assert (
        await client.delete(f"/api/v1/configs/{builtin['id']}", headers=headers)
    ).status_code == 409
    assert (
        await client.patch(
            f"/api/v1/configs/{builtin['id']}", headers=headers, json={"value": "New Site"}
        )
    ).status_code == 200

    deleted = await client.delete(f"/api/v1/configs/{private_id}", headers=headers)
    assert deleted.status_code == 200
    assert (await client.get(f"/api/v1/configs/{private_id}", headers=headers)).status_code == 404


async def test_config_permissions(client):
    await create_test_user("root", is_superuser=True)
    root_headers = auth_headers((await login(client, "root"))["access_token"])
    await create_test_user("viewer", permission_codes=("config:list",))
    viewer_headers = auth_headers((await login(client, "viewer"))["access_token"])

    assert (await client.get("/api/v1/configs", headers=viewer_headers)).status_code == 200
    denied = await client.post(
        "/api/v1/configs",
        headers=viewer_headers,
        json={"key": "x.y", "name": "x", "value": "1"},
    )
    assert denied.status_code == 403
    assert (await client.get("/api/v1/configs")).status_code == 401
    assert (await client.get("/api/v1/configs", headers=root_headers)).status_code == 200


async def test_dict_type_and_item_crud(client):
    headers = await _super_headers(client)

    created = await client.post(
        "/api/v1/dicts",
        headers=headers,
        json={"name": "用户状态", "code": "user_status", "description": "用户启用状态"},
    )
    assert created.status_code == 201, created.text
    dict_type = created.json()["data"]
    assert dict_type["code"] == "user_status"
    assert dict_type["items"] == []

    duplicate_code = await client.post(
        "/api/v1/dicts",
        headers=headers,
        json={"name": "重复", "code": "user_status"},
    )
    assert duplicate_code.status_code == 409
    invalid_code = await client.post(
        "/api/v1/dicts",
        headers=headers,
        json={"name": "非法", "code": "UserStatus"},
    )
    assert invalid_code.status_code == 422

    type_id = dict_type["id"]
    enabled_item = await client.post(
        f"/api/v1/dicts/{type_id}/items",
        headers=headers,
        json={
            "label": "启用",
            "value": "1",
            "sort": 2,
            "tag_type": "success",
        },
    )
    assert enabled_item.status_code == 201, enabled_item.text
    disabled_item = await client.post(
        f"/api/v1/dicts/{type_id}/items",
        headers=headers,
        json={"label": "停用", "value": "0", "sort": 1, "tag_type": "info"},
    )
    assert disabled_item.status_code == 201

    duplicate_value = await client.post(
        f"/api/v1/dicts/{type_id}/items",
        headers=headers,
        json={"label": "重复值", "value": "1"},
    )
    assert duplicate_value.status_code == 409
    invalid_tag = await client.post(
        f"/api/v1/dicts/{type_id}/items",
        headers=headers,
        json={"label": "非法颜色", "value": "2", "tag_type": "purple"},
    )
    assert invalid_tag.status_code == 422

    detail = await client.get(f"/api/v1/dicts/{type_id}", headers=headers)
    assert detail.status_code == 200
    items = detail.json()["data"]["items"]
    assert [item["value"] for item in items] == ["0", "1"]
    assert items[0]["tag_type"] == "info"

    updated_item = await client.patch(
        f"/api/v1/dicts/{type_id}/items/{disabled_item.json()['data']['id']}",
        headers=headers,
        json={"label": "已停用", "sort": 3, "is_enabled": False},
    )
    assert updated_item.status_code == 200
    assert updated_item.json()["data"]["label"] == "已停用"
    assert updated_item.json()["data"]["is_enabled"] is False

    conflict_update = await client.patch(
        f"/api/v1/dicts/{type_id}/items/{disabled_item.json()['data']['id']}",
        headers=headers,
        json={"value": "1"},
    )
    assert conflict_update.status_code == 409

    updated_type = await client.patch(
        f"/api/v1/dicts/{type_id}",
        headers=headers,
        json={"name": "账号状态"},
    )
    assert updated_type.status_code == 200
    assert updated_type.json()["data"]["name"] == "账号状态"

    listed = await client.get("/api/v1/dicts", headers=headers, params={"keyword": "账号"})
    assert listed.status_code == 200
    assert listed.json()["data"]["total"] == 1

    deleted_item = await client.delete(
        f"/api/v1/dicts/{type_id}/items/{enabled_item.json()['data']['id']}",
        headers=headers,
    )
    assert deleted_item.status_code == 200

    deleted_type = await client.delete(f"/api/v1/dicts/{type_id}", headers=headers)
    assert deleted_type.status_code == 200
    async with SessionLocal() as session:
        remaining = (
            await session.execute(
                select(func.count(DictItem.id)).where(DictItem.dict_type_id == type_id)
            )
        ).scalar_one()
    assert remaining == 0


async def test_dict_items_by_code_and_permissions(client):
    headers = await _super_headers(client)
    created = await client.post(
        "/api/v1/dicts",
        headers=headers,
        json={"name": "性别", "code": "gender"},
    )
    type_id = created.json()["data"]["id"]
    for label, value, sort in (("男", "1", 2), ("女", "2", 1)):
        response = await client.post(
            f"/api/v1/dicts/{type_id}/items",
            headers=headers,
            json={"label": label, "value": value, "sort": sort},
        )
        assert response.status_code == 201

    await create_test_user("plain")
    plain_headers = auth_headers((await login(client, "plain"))["access_token"])
    by_code = await client.get("/api/v1/dicts/code/gender", headers=plain_headers)
    assert by_code.status_code == 200
    assert [item["value"] for item in by_code.json()["data"]] == ["2", "1"]
    assert (await client.get("/api/v1/dicts/code/gender")).status_code == 401
    assert (
        await client.get("/api/v1/dicts/code/not_exists", headers=plain_headers)
    ).status_code == 404

    # 停用类型后按编码读取返回 404
    await client.patch(f"/api/v1/dicts/{type_id}", headers=headers, json={"is_enabled": False})
    assert (await client.get("/api/v1/dicts/code/gender", headers=plain_headers)).status_code == 404

    # 仅 dict:list 权限可查看列表但不能写
    await create_test_user("dict_viewer", permission_codes=("dict:list",))
    viewer_headers = auth_headers((await login(client, "dict_viewer"))["access_token"])
    assert (await client.get("/api/v1/dicts", headers=viewer_headers)).status_code == 200
    assert (
        await client.post(
            "/api/v1/dicts", headers=viewer_headers, json={"name": "x", "code": "x_dict"}
        )
    ).status_code == 403
    assert (await client.get("/api/v1/dicts")).status_code == 401
