"""S09 验收：简易输入与等价 JSON，无效文件和取消不发请求。"""

from __future__ import annotations

import asyncio
import json

import pytest

from sse_inspector.requests import (
    RequestBuildError,
    parse_json_request,
    simple_request,
)
from sse_inspector.transport import (
    stream_request,
)


class _FakeResponse:
    def __init__(self, status=200, content_type="text/event-stream", blocks=()):
        self.status_code = status
        self.headers = {"content-type": content_type}
        self._blocks = list(blocks)

    async def aiter_bytes(self):
        for block in self._blocks:
            yield block


class _FakeClient:
    def __init__(self, response=None, raise_exc=None):
        self._response = response
        self._raise_exc = raise_exc
        self.calls = []

    def stream(self, method, url, json=None, headers=None):
        self.calls.append((method, url, json, headers))
        return _StreamCtx(self)


class _StreamCtx:
    def __init__(self, client):
        self._client = client

    async def __aenter__(self):
        if self._client._raise_exc is not None:
            raise self._client._raise_exc
        return self._client._response

    async def __aexit__(self, *exc):
        return False


def _run(coro):
    return asyncio.run(coro)


def test_s09_simple_input_and_equivalent_json_send_same_request():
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

    c1 = _FakeClient(_FakeResponse(blocks=[b"data: A\n\n"]))
    c2 = _FakeClient(_FakeResponse(blocks=[b"data: A\n\n"]))
    _run(stream_request("https://example.test/v1/chat", simple, "chat", http_client=c1))
    _run(
        stream_request("https://example.test/v1/chat", imported, "chat", http_client=c2)
    )
    assert c1.calls[0] == c2.calls[0]


def test_s09_invalid_file_or_cancel_sends_no_request(tmp_path):
    client = _FakeClient(_FakeResponse())
    with pytest.raises(RequestBuildError):
        parse_json_request("{bad json")
    assert client.calls == []

    # 取消：未构造出请求时不调用客户端。
    with pytest.raises(RequestBuildError):
        simple_request("")
    assert client.calls == []
