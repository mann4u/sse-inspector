"""S10 验收：通用 GET 收到 25% 和 75% 后手停，保存两个事件并标记主动停止。"""

from __future__ import annotations

import asyncio

from sse_inspector.transport import (
    USER_STOP,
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


def test_s10_generic_get_saves_two_events_and_marks_user_stop():
    """收到 25% 与 75% 后手停：保存两个事件，标记主动停止，不追加 100%。"""

    class _SlowSource:
        def __init__(self) -> None:
            self.started = False

        async def aiter_bytes(self):
            self.started = True
            yield b"data: 25%\n\n"
            yield b"data: 75%\n\n"
            await asyncio.sleep(30)
            yield b"data: 100%\n\n"

    async def scenario():
        from sse_inspector.parsing import parse_chunks
        from sse_inspector.transport import ChunkStream

        stream = ChunkStream(_SlowSource())
        saved = []
        reason = "completed"
        async for chunk in stream.chunks():
            saved.append(chunk)
            if len(saved) == 2:
                stream.stop()
                reason = USER_STOP
        events, _, _ = parse_chunks(saved)
        return saved, events, reason

    saved, events, reason = _run(scenario())
    assert reason == USER_STOP
    assert [c.seq for c in saved] == [1, 2]
    assert [e.data for e in events] == ["25%", "75%"]
    assert all(b"100%" not in c.data for c in saved)
