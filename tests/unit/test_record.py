"""线上录制入口：边收边写、HTTP 错误与取消的处理。"""

from __future__ import annotations

import asyncio
import contextlib

from sse_inspector.record import record_request
from sse_inspector.recording import load_recording
from sse_inspector.requests import simple_request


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


def test_record_chat_writes_chunks_while_streaming(tmp_path):
    client = _FakeClient(_FakeResponse(blocks=[b"data: A\n\n", b"data: B\n\n"]))
    draft = simple_request("你好", model="demo")
    out = tmp_path / "rec.jsonl"
    outcome = _run(
        record_request(
            "https://example.test/v1/chat",
            out,
            mode="chat",
            draft=draft,
            http_client=client,
        )
    )
    assert outcome.end_reason == "completed"
    assert outcome.session.chunks_written == 2
    assert outcome.session.events_seen == 2
    load = load_recording(out)
    assert load.status == "complete"
    assert load.chunk_count == 2
    assert load.start is not None and load.start.mode == "chat"
    assert load.end is not None and load.end.reason == "completed"
    method, _url, body, _headers = client.calls[0]
    assert method == "POST"
    assert body["stream"] is True


def test_record_sse_generic_get_uses_no_model_headers(tmp_path):
    client = _FakeClient(_FakeResponse(blocks=[b"data: 25%\n\n"]))
    out = tmp_path / "sse.jsonl"
    outcome = _run(
        record_request(
            "https://example.test/stream",
            out,
            mode="sse",
            headers={},
            http_client=client,
        )
    )
    method, _url, body, headers = client.calls[0]
    assert method == "GET"
    assert body is None
    assert headers == {}
    assert outcome.end_reason == "completed"
    assert load_recording(out).chunk_count == 1


def test_record_http_error_writes_error_end_record(tmp_path):
    client = _FakeClient(_FakeResponse(status=401))
    out = tmp_path / "err.jsonl"
    outcome = _run(
        record_request("https://example.test/x", out, mode="sse", http_client=client)
    )
    assert outcome.result.status_code == 401
    assert outcome.end_reason == "error"
    load = load_recording(out)
    assert load.status == "complete"
    assert load.start is not None and load.start.http == 401
    assert load.end is not None and load.end.reason == "error"
    assert load.chunk_count == 0


def test_record_cancel_writes_user_stop(tmp_path):
    class _SlowSource:
        async def aiter_bytes(self):
            yield b"data: A\n\n"
            await asyncio.sleep(30)

    class _SlowResponse(_FakeResponse):
        pass

    response = _FakeResponse()
    response.aiter_bytes = _SlowSource().aiter_bytes  # type: ignore[method-assign]
    client = _FakeClient(response)
    out = tmp_path / "cancel.jsonl"

    async def scenario():
        task = asyncio.create_task(
            record_request(
                "https://example.test/x", out, mode="sse", http_client=client
            )
        )
        await asyncio.sleep(0.05)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    _run(scenario())
    load = load_recording(out)
    assert load.status == "complete"
    assert load.chunk_count == 1
    assert load.end is not None and load.end.reason == "user_stop"


def test_record_surfaces_timeout_as_error_reason(tmp_path):
    import httpx

    client = _FakeClient(raise_exc=httpx.ReadTimeout("silent"))
    out = tmp_path / "timeout.jsonl"
    outcome = _run(
        record_request("https://example.test/x", out, mode="sse", http_client=client)
    )
    assert outcome.end_reason == "error"
    assert outcome.result.reason == "read_silence"
    assert load_recording(out).chunk_count == 0
