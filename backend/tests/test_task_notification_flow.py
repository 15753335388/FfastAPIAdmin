"""异步任务与站内通知集成测试：通知收发、邮件任务、失败重试与权限边界。"""

import pytest
from pydantic import SecretStr

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.task import Task, TaskStatus
from app.services.email import EmailService
from app.services.task_handlers import TASK_HANDLERS
from tests.helpers import auth_headers, create_test_user, login


async def _super_headers(client) -> dict[str, str]:
    await create_test_user("root", is_superuser=True)
    return auth_headers((await login(client, "root"))["access_token"])


async def _headers(client, username: str) -> dict[str, str]:
    return auth_headers((await login(client, username))["access_token"])


async def _create_task(
    *,
    task_type: str = "test.flaky",
    status: str = TaskStatus.FAILED,
    payload: str = "{}",
    max_attempts: int = 3,
    created_by: str | None = "root",
) -> int:
    async with SessionLocal() as session:
        task = Task(
            task_type=task_type,
            status=status,
            payload=payload,
            attempts=1 if status == TaskStatus.FAILED else 0,
            max_attempts=max_attempts,
            last_error="previous failure" if status == TaskStatus.FAILED else None,
            created_by_username=created_by,
        )
        session.add(task)
        await session.commit()
        return task.id


async def test_notification_send_and_user_actions(client):
    headers = await _super_headers(client)
    alice_id = await create_test_user("alice", email="alice@example.com")
    bob_id = await create_test_user("bob", email="bob@example.com")
    await create_test_user("plain")

    send = await client.post(
        "/api/v1/notifications/send",
        headers=headers,
        json={
            "title": "系统维护通知",
            "content": "今晚 23:00 进行维护",
            "level": "warning",
            "target_type": "users",
            "user_ids": [alice_id, bob_id],
        },
    )
    assert send.status_code == 200, send.text
    assert send.json()["data"] == {"notification_count": 2, "email_task_count": 0}

    missing = await client.post(
        "/api/v1/notifications/send",
        headers=headers,
        json={
            "title": "缺失用户",
            "content": "内容",
            "target_type": "users",
            "user_ids": [999999],
        },
    )
    assert missing.status_code == 400

    empty_users = await client.post(
        "/api/v1/notifications/send",
        headers=headers,
        json={"title": "空目标", "content": "内容", "target_type": "users", "user_ids": []},
    )
    assert empty_users.status_code == 422

    alice_headers = await _headers(client, "alice")
    listing = await client.get("/api/v1/notifications", headers=alice_headers)
    assert listing.status_code == 200, listing.text
    assert listing.json()["data"]["total"] == 1
    notification = listing.json()["data"]["items"][0]
    assert notification["title"] == "系统维护通知"
    assert notification["level"] == "warning"
    assert notification["is_read"] is False
    assert notification["sender_name"] == "root"
    notification_id = notification["id"]

    unread = await client.get("/api/v1/notifications/unread-count", headers=alice_headers)
    assert unread.json()["data"] == {"count": 1}

    unread_only = await client.get(
        "/api/v1/notifications", headers=alice_headers, params={"is_read": False}
    )
    assert unread_only.json()["data"]["total"] == 1
    read_only = await client.get(
        "/api/v1/notifications", headers=alice_headers, params={"is_read": True}
    )
    assert read_only.json()["data"]["total"] == 0

    bob_headers = await _headers(client, "bob")
    other_read = await client.post(
        f"/api/v1/notifications/{notification_id}/read", headers=bob_headers
    )
    assert other_read.status_code == 404
    other_delete = await client.delete(
        f"/api/v1/notifications/{notification_id}", headers=bob_headers
    )
    assert other_delete.status_code == 404

    marked = await client.post(
        f"/api/v1/notifications/{notification_id}/read", headers=alice_headers
    )
    assert marked.status_code == 200
    assert marked.json()["data"]["is_read"] is True
    assert marked.json()["data"]["read_at"] is not None
    unread = await client.get("/api/v1/notifications/unread-count", headers=alice_headers)
    assert unread.json()["data"]["count"] == 0

    # 再次发送给 alice 后测试全部已读与删除
    again = await client.post(
        "/api/v1/notifications/send",
        headers=headers,
        json={
            "title": "第二条通知",
            "content": "内容",
            "target_type": "users",
            "user_ids": [alice_id],
        },
    )
    assert again.status_code == 200
    read_all = await client.post("/api/v1/notifications/read-all", headers=alice_headers)
    assert read_all.json()["data"] == {"updated": 1}
    read_all_again = await client.post("/api/v1/notifications/read-all", headers=alice_headers)
    assert read_all_again.json()["data"] == {"updated": 0}

    deleted = await client.delete(f"/api/v1/notifications/{notification_id}", headers=alice_headers)
    assert deleted.status_code == 200
    remaining = await client.get("/api/v1/notifications", headers=alice_headers)
    assert remaining.json()["data"]["total"] == 1

    # 发送给全部启用用户
    broadcast = await client.post(
        "/api/v1/notifications/send",
        headers=headers,
        json={"title": "全员通知", "content": "内容", "target_type": "all"},
    )
    assert broadcast.status_code == 200
    # root + alice + bob + plain 共 4 个启用用户
    assert broadcast.json()["data"]["notification_count"] == 4

    plain_headers = await _headers(client, "plain")
    forbidden = await client.post(
        "/api/v1/notifications/send",
        headers=plain_headers,
        json={"title": "无权发送", "content": "内容", "target_type": "all"},
    )
    assert forbidden.status_code == 403


async def test_send_notification_with_email_enqueues_and_executes_task(client):
    headers = await _super_headers(client)
    alice_id = await create_test_user("alice", email="alice@example.com")
    bob_id = await create_test_user("bob")

    response = await client.post(
        "/api/v1/notifications/send",
        headers=headers,
        json={
            "title": "带邮件的通知",
            "content": "请查收",
            "target_type": "users",
            "user_ids": [alice_id, bob_id],
            "also_email": True,
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["data"] == {"notification_count": 2, "email_task_count": 1}

    tasks = await client.get("/api/v1/tasks", headers=headers)
    assert tasks.status_code == 200, tasks.text
    data = tasks.json()["data"]
    assert data["total"] == 1
    task = data["items"][0]
    assert task["task_type"] == "email.send"
    assert task["status"] == "success"
    assert task["attempts"] == 1
    assert task["payload"] == {
        "to": "alice@example.com",
        "subject": "带邮件的通知",
        "content": "请查收",
    }
    assert "alice@example.com" in task["result"]
    assert task["created_by_username"] == "root"

    detail = await client.get(f"/api/v1/tasks/{task['id']}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["data"]["status"] == "success"

    alice_headers = await _headers(client, "alice")
    unread = await client.get("/api/v1/notifications/unread-count", headers=alice_headers)
    assert unread.json()["data"]["count"] == 1


async def test_task_failure_retry_and_permissions(client, monkeypatch):
    await create_test_user("root", is_superuser=True)
    headers = await _headers(client, "root")
    await create_test_user("viewer", permission_codes=("task:list", "task:read"))
    viewer_headers = await _headers(client, "viewer")
    await create_test_user("outsider")

    handler_state = {"fail": True}

    async def flaky_handler(_session, _payload) -> str:
        if handler_state["fail"]:
            raise RuntimeError("模拟处理失败")
        return "处理成功"

    monkeypatch.setitem(TASK_HANDLERS, "test.flaky", flaky_handler)

    task_id = await _create_task(status=TaskStatus.FAILED, payload='{"k": 1}')

    retry = await client.post(f"/api/v1/tasks/{task_id}/retry", headers=headers)
    assert retry.status_code == 200, retry.text
    failed = retry.json()["data"]
    assert failed["status"] == "failed"
    assert failed["attempts"] == 3
    assert "模拟处理失败" in failed["last_error"]
    assert failed["payload"] == {"k": 1}

    handler_state["fail"] = False
    retry_again = await client.post(f"/api/v1/tasks/{task_id}/retry", headers=headers)
    assert retry_again.status_code == 200, retry_again.text
    succeeded = retry_again.json()["data"]
    assert succeeded["status"] == "success"
    assert succeeded["attempts"] == 1
    assert succeeded["result"] == "处理成功"
    assert succeeded["last_error"] is None

    not_failed = await client.post(f"/api/v1/tasks/{task_id}/retry", headers=headers)
    assert not_failed.status_code == 400

    missing = await client.post("/api/v1/tasks/999999/retry", headers=headers)
    assert missing.status_code == 404
    assert (await client.get("/api/v1/tasks/999999", headers=headers)).status_code == 404

    # 权限边界
    assert (await client.get("/api/v1/tasks", headers=viewer_headers)).status_code == 200
    assert (await client.get(f"/api/v1/tasks/{task_id}", headers=viewer_headers)).status_code == 200
    assert (
        await client.post(f"/api/v1/tasks/{task_id}/retry", headers=viewer_headers)
    ).status_code == 403
    outsider_headers = await _headers(client, "outsider")
    assert (await client.get("/api/v1/tasks", headers=outsider_headers)).status_code == 403
    assert (
        await client.get(f"/api/v1/tasks/{task_id}", headers=outsider_headers)
    ).status_code == 403


async def test_task_list_filters_and_pagination(client):
    headers = await _super_headers(client)
    await _create_task(task_type="email.send", status=TaskStatus.SUCCESS, created_by="root")
    await _create_task(task_type="email.send", status=TaskStatus.FAILED, created_by="alice")
    await _create_task(task_type="demo.other", status=TaskStatus.FAILED, created_by="root")

    by_status = await client.get("/api/v1/tasks", headers=headers, params={"status": "failed"})
    assert by_status.json()["data"]["total"] == 2
    by_type = await client.get("/api/v1/tasks", headers=headers, params={"task_type": "email.send"})
    assert by_type.json()["data"]["total"] == 2
    by_keyword = await client.get("/api/v1/tasks", headers=headers, params={"keyword": "alice"})
    assert by_keyword.json()["data"]["total"] == 1
    by_type_keyword = await client.get("/api/v1/tasks", headers=headers, params={"keyword": "demo"})
    assert by_type_keyword.json()["data"]["total"] == 1

    paged = await client.get("/api/v1/tasks", headers=headers, params={"page": 2, "page_size": 2})
    data = paged.json()["data"]
    assert data["total"] == 3
    assert len(data["items"]) == 1
    assert data["items"][0]["task_type"] == "email.send"

    future = await client.get(
        "/api/v1/tasks", headers=headers, params={"created_from": "2099-01-01T00:00:00"}
    )
    assert future.json()["data"]["total"] == 0


async def test_email_service_backends(monkeypatch):
    base = get_settings()

    console_service = EmailService(base.model_copy(update={"email_backend": "console"}))
    result = await console_service.send(to="a@example.com", subject="主题", content="正文")
    assert result == "console:a@example.com"

    captured: dict = {}

    async def fake_send(message, **kwargs):
        captured["message"] = message
        captured["kwargs"] = kwargs
        return ({}, "250 OK")

    monkeypatch.setattr("app.services.email.aiosmtplib.send", fake_send)
    smtp_settings = base.model_copy(
        update={
            "email_backend": "smtp",
            "smtp_host": "smtp.example.com",
            "smtp_port": 465,
            "smtp_username": "mailer",
            "smtp_password": SecretStr("smtp-secret"),
            "smtp_from": "admin@example.com",
            "smtp_from_name": "Admin",
            "smtp_use_tls": True,
            "smtp_start_tls": False,
        }
    )
    result = await EmailService(smtp_settings).send(
        to="b@example.com", subject="测试邮件", content="邮件正文"
    )
    assert result == "smtp:b@example.com"
    message = captured["message"]
    assert message["To"] == "b@example.com"
    assert message["Subject"] == "测试邮件"
    assert "admin@example.com" in message["From"]
    assert "邮件正文" in message.get_content()
    kwargs = captured["kwargs"]
    assert kwargs["hostname"] == "smtp.example.com"
    assert kwargs["port"] == 465
    assert kwargs["username"] == "mailer"
    assert kwargs["password"] == "smtp-secret"
    assert kwargs["use_tls"] is True
    assert kwargs["start_tls"] is False

    async def failing_send(message, **kwargs):
        raise RuntimeError("连接失败")

    monkeypatch.setattr("app.services.email.aiosmtplib.send", failing_send)
    with pytest.raises(RuntimeError):
        await EmailService(smtp_settings).send(to="c@example.com", subject="会失败", content="正文")

    with pytest.raises(ValueError):
        await EmailService(smtp_settings).send(
            to="c@example.com", subject="第一行\n第二行", content="正文"
        )


async def test_send_email_endpoint(client):
    headers = await _super_headers(client)
    await create_test_user("plain")
    plain_headers = await _headers(client, "plain")

    payload = {
        "to": ["A@Example.com", "a@example.com", " b@example.com ", ""],
        "subject": " 独立邮件主题 ",
        "content": " 第一行\n第二行 ",
    }
    forbidden = await client.post("/api/v1/emails/send", headers=plain_headers, json=payload)
    assert forbidden.status_code == 403

    response = await client.post("/api/v1/emails/send", headers=headers, json=payload)
    assert response.status_code == 200, response.text
    assert response.json()["data"] == {"task_count": 2}

    tasks = await client.get("/api/v1/tasks", headers=headers, params={"task_type": "email.send"})
    items = tasks.json()["data"]["items"]
    assert len(items) == 2
    recipients = {item["payload"]["to"] for item in items}
    assert recipients == {"A@example.com", "b@example.com"}
    for item in items:
        assert item["payload"]["subject"] == "独立邮件主题"
        assert item["payload"]["content"] == "第一行\n第二行"
        assert item["status"] == "success"
        assert item["payload"]["to"] in item["result"]
        assert item["created_by_username"] == "root"

    # 独立发邮件不创建站内通知
    notifications = await client.get("/api/v1/notifications", headers=headers)
    assert notifications.json()["data"]["total"] == 0

    invalid_cases = [
        {"to": [], "subject": "主题", "content": "正文"},
        {"to": ["", "  "], "subject": "主题", "content": "正文"},
        {"to": ["not-an-email"], "subject": "主题", "content": "正文"},
        {
            "to": [f"user{index}@example.com" for index in range(51)],
            "subject": "主题",
            "content": "正文",
        },
        {"to": ["a@example.com"], "subject": "第一行\n第二行", "content": "正文"},
        {"to": ["a@example.com"], "subject": "主题", "content": "   "},
    ]
    for body in invalid_cases:
        bad = await client.post("/api/v1/emails/send", headers=headers, json=body)
        assert bad.status_code == 422, (body, bad.text)
