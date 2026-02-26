"""S12 验收：录制及日志无合成标记或密钥，通用 GET 不携带模型凭据。"""

from __future__ import annotations

import asyncio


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


def test_s12_recording_and_log_have_no_marker_or_key(tmp_path):
    from sse_inspector.diagnostics import (
        SYNTHETIC_MARKER,
        contains_secret,
        find_synthetic_marker,
        redact_text,
    )
    from sse_inspector.recording import (
        FORMAT_VERSION,
        ChunkRecord,
        EndRecord,
        RecordingWriter,
        StartRecord,
    )

    path = tmp_path / "rec.jsonl"
    writer = RecordingWriter(path)
    writer.start(StartRecord(v=FORMAT_VERSION, mode="chat", http=200))
    writer.append_chunk(ChunkRecord(1, 1_000, b"data: A\n\n"))
    writer.finish(EndRecord(t_us=2_000, reason="completed", count=1))
    raw = path.read_text(encoding="utf-8")
    assert not find_synthetic_marker(raw)
    assert not contains_secret(raw)
    log_line = redact_text(
        f"request marker={SYNTHETIC_MARKER} key=sk-test", ("sk-test",)
    )
    assert SYNTHETIC_MARKER not in log_line
    assert "sk-test" not in log_line
