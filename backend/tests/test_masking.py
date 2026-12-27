"""脱敏与请求摘要工具单元测试。"""

import json

from app.utils.masking import (
    MAX_SUMMARY_LENGTH,
    build_request_summary,
    mask_query_string,
    mask_sensitive,
    sanitize_text,
)


def test_mask_sensitive_recurses_and_ignores_case():
    payload = {
        "username": "alice",
        "Password": "p1",
        "profile": {"new_password": "p2", "nickname": "a"},
        "items": [{"access_token": "t1", "name": "x"}, {"API_KEY": "k1"}],
        "nested": [{"secret": {"deep": "s"}}],
    }
    masked = mask_sensitive(payload)
    assert masked["username"] == "alice"
    assert masked["Password"] == "***"
    assert masked["profile"] == {"new_password": "***", "nickname": "a"}
    assert masked["items"] == [{"access_token": "***", "name": "x"}, {"API_KEY": "***"}]
    assert masked["nested"] == [{"secret": "***"}]


def test_mask_query_string():
    result = mask_query_string("page=1&token=abc&keyword=%E6%B5%8B%E8%AF%95&refresh_token=xyz")
    assert "page=1" in result
    assert "token=***" in result
    assert "refresh_token=***" in result
    assert "abc" not in result and "xyz" not in result
    assert mask_query_string("") == ""


def test_build_request_summary_json_masks_before_serializing():
    body = json.dumps(
        {"username": "newbie", "password": "Secret123!", "nested": {"token": "super-secret-token"}}
    ).encode()
    summary = build_request_summary(
        query_string="", content_type="application/json; charset=utf-8", body=body
    )
    assert "newbie" in summary
    assert "Secret123!" not in summary
    assert "super-secret-token" not in summary
    assert summary.count("***") == 2


def test_build_request_summary_invalid_json_never_keeps_raw_body():
    summary = build_request_summary(
        query_string="", content_type="application/json", body=b'{"password":"Secret123!"'
    )
    assert summary == "[非 JSON 请求体]"
    assert "Secret123!" not in summary


def test_build_request_summary_multipart_and_query_and_truncate():
    assert (
        build_request_summary(
            query_string="", content_type="multipart/form-data; boundary=abc", body=b"raw"
        )
        == "multipart/form-data"
    )
    query_summary = build_request_summary(
        query_string="token=abc&keyword=test", content_type="", body=b""
    )
    assert query_summary == "query: token=***&keyword=test"
    assert build_request_summary(query_string="", content_type="", body=b"") == "-"

    large = json.dumps({"data": "x" * 1000}).encode()
    summary = build_request_summary(query_string="", content_type="application/json", body=large)
    assert len(summary) == MAX_SUMMARY_LENGTH


def test_sanitize_text_strips_control_chars_and_truncates():
    assert sanitize_text("a\r\nb\x00c", 50) == "abc"
    assert sanitize_text("abcdef", 3) == "abc"
    assert sanitize_text(None, 10) == ""
