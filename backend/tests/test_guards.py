"""管理保护规则：内置角色不可删除、最后一个超管不可降权、普通管理员不能改超管。"""

from app.core.permissions import SUPER_ADMIN_ROLE_CODE, SUPER_ADMIN_ROLE_NAME, Perm
from app.db.session import SessionLocal
from app.models.role import Role
from tests.helpers import auth_headers, create_test_user, login


async def test_builtin_role_and_last_superuser_protection(client):
    admin_id = await create_test_user("admin", is_superuser=True)

    async with SessionLocal() as session:
        role = Role(
            name=SUPER_ADMIN_ROLE_NAME,
            code=SUPER_ADMIN_ROLE_CODE,
            description="内置角色",
            is_builtin=True,
        )
        session.add(role)
        await session.commit()
        builtin_role_id = role.id

    tokens = await login(client, "admin")
    headers = auth_headers(tokens["access_token"])

    delete_builtin = await client.delete(f"/api/v1/roles/{builtin_role_id}", headers=headers)
    assert delete_builtin.status_code == 409

    rename_builtin_code = await client.patch(
        f"/api/v1/roles/{builtin_role_id}", headers=headers, json={"code": "renamed_admin"}
    )
    assert rename_builtin_code.status_code == 400

    self_delete = await client.delete(f"/api/v1/users/{admin_id}", headers=headers)
    assert self_delete.status_code == 400

    self_disable = await client.patch(
        f"/api/v1/users/{admin_id}", headers=headers, json={"is_active": False}
    )
    assert self_disable.status_code == 400

    self_demote = await client.patch(
        f"/api/v1/users/{admin_id}", headers=headers, json={"is_superuser": False}
    )
    assert self_demote.status_code == 409


async def test_non_superuser_cannot_modify_superuser(client):
    admin_id = await create_test_user("admin", is_superuser=True)
    await create_test_user("operator", permission_codes=(Perm.USER_UPDATE,))

    operator_tokens = await login(client, "operator")
    response = await client.patch(
        f"/api/v1/users/{admin_id}",
        headers=auth_headers(operator_tokens["access_token"]),
        json={"nickname": "越权修改"},
    )
    assert response.status_code == 403
