"""HTTPX 客户端：POST 模型请求、GET 订阅、停止与超时分类（用受控响应替身）。"""

from __future__ import annotations

import asyncio

from sse_inspector.requests import simple_request
from sse_inspector.transport import (
    COMPLETED,
    CONNECTION_ERROR,
    CONTENT_TYPE_MISMATCH,
    HTTP_AUTH_ERROR,
    HTTP_RATE_LIMITED,
    USER_STOP,
    auth_headers_from_env,
    classify_content_type,
    stream_request,
    wait_with_stop,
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


def test_model_request_uses_post_with_streaming_body():
    client = _FakeClient(_FakeResponse(blocks=[b"data: A\n\n"]))
    draft = simple_request("你好", model="demo")
    result = _run(
        stream_request(
            "https://example.test/v1/chat", draft, "chat", http_client=client
        )
    )
    method, url, body, _headers = client.calls[0]
    assert method == "POST"
    assert url == "https://example.test/v1/chat"
    assert body["stream"] is True
    assert result.reason == COMPLETED
    assert [c.data for c in result.chunks] == [b"data: A\n\n"]


def test_generic_subscription_uses_get_without_model_body():
    client = _FakeClient(_FakeResponse(blocks=[b"data: 25\n\n"]))
    result = _run(
        stream_request("https://example.test/stream", None, "sse", http_client=client)
    )
    method, _url, body, _headers = client.calls[0]
    assert method == "GET"
    assert body is None
    assert result.reason == COMPLETED


def test_auth_and_rate_limit_status_are_classified():
    for status, expected in [
        (401, HTTP_AUTH_ERROR),
        (403, HTTP_AUTH_ERROR),
        (429, HTTP_RATE_LIMITED),
    ]:
        client = _FakeClient(_FakeResponse(status=status))
        result = _run(
            stream_request("https://example.test/x", None, "sse", http_client=client)
        )
        assert result.reason == expected
        assert result.chunks == []


def test_content_type_mismatch_is_classified():
    assert classify_content_type("application/json", "sse") == CONTENT_TYPE_MISMATCH
    assert classify_content_type("text/event-stream; charset=utf-8", "sse") is None
    assert classify_content_type(None, "chat") == CONTENT_TYPE_MISMATCH
    client = _FakeClient(_FakeResponse(content_type="text/html"))
    result = _run(
        stream_request("https://example.test/x", None, "sse", http_client=client)
    )
    assert result.reason == CONTENT_TYPE_MISMATCH


def test_connection_error_is_classified_without_raw_message():
    client = _FakeClient(raise_exc=OSError("boom"))
    result = _run(
        stream_request("https://example.test/x", None, "sse", http_client=client)
    )
    assert result.reason == CONNECTION_ERROR
    assert result.failure is not None
    assert "boom" not in result.failure.detail


def test_timeout_is_classified_as_read_silence():
    import httpx

    client = _FakeClient(raise_exc=httpx.ReadTimeout("silent"))
    result = _run(
        stream_request("https://example.test/x", None, "sse", http_client=client)
    )
    assert result.reason == "read_silence"


def test_stop_exits_waiting_without_fake_content():
    async def never():
        await asyncio.sleep(30)

    async def scenario():
        stop = asyncio.Event()
        task = asyncio.create_task(wait_with_stop(never(), stop))
        await asyncio.sleep(0)
        stop.set()
        return await asyncio.wait_for(task, timeout=1)

    result = _run(scenario())
    assert result.reason == USER_STOP
    assert result.chunks == []


def test_auth_headers_come_from_env_only(monkeypatch):
    monkeypatch.delenv("SSE_INSPECTOR_API_KEY", raising=False)
    assert auth_headers_from_env() == {}
    monkeypatch.setenv("SSE_INSPECTOR_API_KEY", "sk-test")
    assert auth_headers_from_env() == {"Authorization": "Bearer sk-test"}
