"""S15 验收：十万条合成事件的慢刷新与写入失败。

正常写入时统计一致，失败明确报告，文件可识别有效前缀。
"""

from __future__ import annotations

from sse_inspector.recording import (
    FORMAT_VERSION,
    ChunkRecord,
    EndRecord,
    RecordingWriter,
    StartRecord,
    load_recording,
    parse_recording_lines,
)
from sse_inspector.recording.index import RecordingIndex
from sse_inspector.replay import replay_file
from sse_inspector.ui.layout import PageWindow, memory_guard


def _write_many_events(tmp_path, count: int):
    path = tmp_path / "many.jsonl"
    writer = RecordingWriter(path)
    writer.start(StartRecord(v=FORMAT_VERSION, mode="sse"))
    for i in range(1, count + 1):
        payload = f"data: {i}\n\n".encode()
        writer.append_chunk(ChunkRecord(i, i * 1_000, payload))
    writer.finish(EndRecord(t_us=(count + 1) * 1_000, reason="completed", count=count))
    return path


def test_s15_hundred_thousand_events_stats_consistent(tmp_path):
    path = _write_many_events(tmp_path, 100_000)
    load = load_recording(path)
    assert load.status == "complete"
    assert load.chunk_count == 100_000
    assert load.end is not None and load.end.count == 100_000
    index = RecordingIndex.build(path)
    assert len(index.chunk_entries()) == 100_000
    window = PageWindow(total=100_000)
    assert len(window.indices) == 50
    assert memory_guard(50, 100_000) == 50
    from sse_inspector.recording import ChunkRecord as _ChunkRecord

    first = index.read_record(index.chunk_entries()[0])
    last = index.read_record(index.chunk_entries()[-1])
    assert isinstance(first, _ChunkRecord) and isinstance(last, _ChunkRecord)
    assert first.data == b"data: 1\n\n"
    assert last.data == b"data: 100000\n\n"


def test_s15_write_failure_reports_and_leaves_recognizable_prefix(
    tmp_path, monkeypatch
):
    path = tmp_path / "broken.jsonl"
    writer = RecordingWriter(path)
    writer.start(StartRecord(v=FORMAT_VERSION, mode="sse"))
    for i in range(1, 6):
        writer.append_chunk(ChunkRecord(i, i * 1_000, f"data: {i}\n\n".encode()))

    def boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(writer._file, "write", boom)
    from sse_inspector.recording import RecordingWriteError

    try:
        writer.append_chunk(ChunkRecord(6, 6_000, b"data: 6\n\n"))
    except RecordingWriteError as exc:
        assert "最后写入块 5" in exc.position
    else:
        raise AssertionError("应当报告写入失败")
    writer.abort()
    assert not path.exists()
    assert not (tmp_path / "broken.jsonl.tmp").exists()


def test_s15_failed_finish_keeps_previous_complete_prefix_readable(tmp_path):
    path = tmp_path / "partial.jsonl"
    writer = RecordingWriter(path)
    writer.start(StartRecord(v=FORMAT_VERSION, mode="sse"))
    for i in range(1, 4):
        writer.append_chunk(ChunkRecord(i, i * 1_000, f"data: {i}\n\n".encode()))
    writer.close_for_test()
    load = load_recording(path.with_name("partial.jsonl.tmp"))
    assert load.status == "missing_end"
    assert load.chunk_count == 3
    replay = replay_file(path.with_name("partial.jsonl.tmp"))
    assert [e.data for e in replay.events] == ["1", "2", "3"]


def test_s15_parse_recording_lines_reports_prefix_on_corruption():
    lines = [
        '{"kind":"start","v":1,"mode":"sse","unit":"us"}',
        '{"kind":"chunk","seq":1,"t":1000,"b64":"ZGF0YTogMQoK"}',
        '{"kind":"chunk","seq":3,"t":3000,"b64":"ZGF0YTogMwoK"}',
    ]
    load = parse_recording_lines(lines)
    assert load.status == "corrupt"
    assert load.error_line == 3
    assert load.chunk_count == 1
