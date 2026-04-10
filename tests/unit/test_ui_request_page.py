"""请求页：简易输入、JSON 导入、预览、错误与取消。"""

from __future__ import annotations

import json

from sse_inspector.ui.request_page import MODE_JSON, MODE_SIMPLE, RequestPage


def test_request_page_simple_input_builds_preview():
    page = RequestPage()
    state = page.set_simple("你好", "demo-model")
    assert state.mode == MODE_SIMPLE
    assert state.can_send
    assert "模型：demo-model" in state.preview_text
    assert '"messages"' in state.preview_text


def test_request_page_json_import_and_non_stream_notice(tmp_path):
    path = tmp_path / "req.json"
    path.write_text(
        json.dumps({"model": "m", "stream": False, "messages": []}), encoding="utf-8"
    )
    page = RequestPage()
    state = page.set_json_file(str(path))
    assert state.mode == MODE_JSON
    assert state.can_send
    assert "原文件保持不变" in state.preview_text


def test_request_page_invalid_json_reports_error_and_blocks_send(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{oops", encoding="utf-8")
    page = RequestPage()
    state = page.set_json_file(str(path))
    assert not state.can_send
    assert "JSON 解析失败" in state.error


def test_request_page_cancel_clears_draft():
    page = RequestPage()
    page.set_simple("你好", "m")
    state = page.cancel()
    assert state.draft is None
    assert not state.can_send
    assert state.preview_text == ""
