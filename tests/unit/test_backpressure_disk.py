"""队列背压与磁盘失败：写入变慢时等待并显示积压，磁盘失败报告最后写入位置。"""

from __future__ import annotations

from sse_inspector.recording import (
    FORMAT_VERSION,
    ChunkRecord,
    EndRecord,
    RecordingWriteError,
    RecordingWriter,
    StartRecord,
)
from sse_inspector.transport import ChunkStream


def test_writer_reports_last_written_position_on_disk_failure(tmp_path, monkeypatch):
    path = tmp_path / "rec.jsonl"
    writer = RecordingWriter(path)
    writer.start(StartRecord(v=FORMAT_VERSION, mode="sse"))
    writer.append_chunk(ChunkRecord(1, 1_000, b"a"))

    def boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(writer._file, "write", boom)
    try:
        writer.append_chunk(ChunkRecord(2, 2_000, b"b"))
    except RecordingWriteError as exc:
        assert exc.last_written_seq == 1
        assert exc.line_no == 2
        assert "最后写入块 1" in exc.position
    else:
        raise AssertionError("应当抛出 RecordingWriteError")


def test_writer_rejects_count_mismatch_on_finish(tmp_path):
    path = tmp_path / "rec.jsonl"
    writer = RecordingWriter(path)
    writer.start(StartRecord(v=FORMAT_VERSION, mode="sse"))
    writer.append_chunk(ChunkRecord(1, 1_000, b"a"))
    try:
        writer.finish(EndRecord(t_us=2_000, reason="completed", count=9))
    except RecordingWriteError as exc:
        assert "不匹配" in str(exc)
    else:
        raise AssertionError("应当抛出 RecordingWriteError")


def test_stream_reports_backlog_when_queue_is_bounded():
    import asyncio

    class _Source:
        async def aiter_bytes(self):
            yield b"a"

    async def scenario():
        stream = ChunkStream(_Source(), max_queue=4)
        assert stream.max_queue == 4
        assert stream.backlog == 0
        out = [c async for c in stream.chunks()]
        return out, stream

    out, stream = asyncio.run(scenario())
    assert len(out) == 1
    assert stream.backlog == 0
