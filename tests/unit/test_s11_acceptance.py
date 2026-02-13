"""S11 验收：认证失败、限流、心跳后静默、等待时停止。"""

from __future__ import annotations

import asyncio

from sse_inspector.transport import (
    CONNECTION_ERROR,
    CONTENT_TYPE_MISMATCH,
    HTTP_AUTH_ERROR,
    HTTP_RATE_LIMITED,
    READ_SILENCE,
    USER_STOP,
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


def test_s11_error_classification_matrix():
    cases = [
        (_FakeResponse(status=401), HTTP_AUTH_ERROR),
        (_FakeResponse(status=429), HTTP_RATE_LIMITED),
        (_FakeResponse(content_type="text/html"), CONTENT_TYPE_MISMATCH),
        (_FakeClient(raise_exc=OSError("refused")), CONNECTION_ERROR),
    ]
    for client, expected in cases:
        if isinstance(client, _FakeClient):
            result = _run(
                stream_request(
                    "https://example.test/x", None, "sse", http_client=client
                )
            )
        else:
            result = _run(
                stream_request(
                    "https://example.test/x",
                    None,
                    "sse",
                    http_client=_FakeClient(client),
                )
            )
        assert result.reason == expected


def test_s11_read_silence_is_distinct_from_user_stop():
    import httpx

    client = _FakeClient(raise_exc=httpx.ReadTimeout("silent"))
    result = _run(
        stream_request("https://example.test/x", None, "sse", http_client=client)
    )
    assert result.reason == READ_SILENCE
    assert result.reason != USER_STOP


def test_s11_stop_exits_waiting_without_fake_body():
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
