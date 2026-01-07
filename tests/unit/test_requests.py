"""S09 前半：简易输入与 JSON 导入等价、无效文件与取消。"""

from __future__ import annotations

import json

import pytest

from sse_inspector.requests import (
    RequestBuildError,
    build_preview,
    load_json_request,
    parse_json_request,
    simple_request,
)


def test_simple_input_builds_one_user_message():
    draft = simple_request("你好", model="demo-model")
    assert draft.messages == [{"role": "user", "content": "你好"}]
    assert draft.model == "demo-model"
    assert draft.stream is True
    assert draft.body()["messages"] == [{"role": "user", "content": "你好"}]


def test_simple_input_rejects_empty_prompt():
    with pytest.raises(RequestBuildError) as exc:
        simple_request("   ")
    assert exc.value.error.field == "messages"


def test_simple_input_and_equivalent_json_produce_same_body():
    simple = simple_request("你好", model="demo-model")
    raw = json.dumps(
        {
            "model": "demo-model",
            "stream": True,
            "messages": [{"role": "user", "content": "你好"}],
        },
        ensure_ascii=False,
    )
    imported = parse_json_request(raw)
    assert imported.body() == simple.body()
    assert imported.stream is True
    assert imported.stream_changed is False


def test_json_import_preserves_model_history_and_tools(tmp_path):
    payload = {
        "model": "demo-model",
        "stream": True,
        "messages": [
            {"role": "system", "content": "系统"},
            {"role": "user", "content": "你好"},
        ],
        "tools": [
            {
                "type": "function",
                "function": {"name": "get_weather", "parameters": {}},
            }
        ],
        "temperature": 0.2,
    }
    path = tmp_path / "req.json"
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    before = path.read_text(encoding="utf-8")
    draft = load_json_request(path)
    assert draft.messages == payload["messages"]
    assert draft.tools == payload["tools"]
    assert draft.extra == {"temperature": 0.2}
    assert path.read_text(encoding="utf-8") == before


def test_json_import_non_stream_prompts_change_and_keeps_file(tmp_path):
    path = tmp_path / "req.json"
    path.write_text(
        json.dumps({"model": "m", "stream": False, "messages": []}),
        encoding="utf-8",
    )
    before = path.read_text(encoding="utf-8")
    draft = load_json_request(path)
    assert draft.stream is True
    assert draft.stream_changed is True
    assert path.read_text(encoding="utf-8") == before
    preview = build_preview(draft)
    assert any("原文件保持不变" in line for line in preview.lines())


def test_invalid_json_reports_line_and_column():
    with pytest.raises(RequestBuildError) as exc:
        parse_json_request('{"model": "m",\n "messages": [}')
    err = exc.value.error
    assert err.line is not None and err.column is not None
    assert "JSON 解析失败" in err.describe()


def test_missing_model_or_messages_reports_field():
    with pytest.raises(RequestBuildError) as exc:
        parse_json_request(json.dumps({"messages": []}))
    assert exc.value.error.field == "model"
    with pytest.raises(RequestBuildError) as exc2:
        parse_json_request(json.dumps({"model": "m"}))
    assert exc2.value.error.field == "messages"


def test_missing_file_reports_error(tmp_path):
    with pytest.raises(RequestBuildError) as exc:
        load_json_request(tmp_path / "nope.json")
    assert "文件不存在" in exc.value.error.describe()


def test_preview_shows_service_model_stream_and_body():
    draft = simple_request("你好", model="demo-model", service="chat")
    preview = build_preview(draft)
    text = "\n".join(preview.lines())
    assert "服务：chat" in text
    assert "模型：demo-model" in text
    assert "流式：是" in text
    assert '"stream": true' in text
    assert '"messages"' in text


def test_preview_redacts_sensitive_fields():
    draft = simple_request("你好", model="demo-model")
    draft.extra = {"api_key": "sk-test", "nested": {"Authorization": "Bearer x"}}
    preview = build_preview(draft)
    text = "\n".join(preview.lines())
    assert "sk-test" not in text
    assert "Bearer x" not in text
    assert "api_key" in preview.redacted_fields
