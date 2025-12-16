"""S06：第 01 节样例写入 JSONL 再读回，两个事件间隔 240 毫秒。"""

from __future__ import annotations

import json

from fixtures.chunks import PLAN_SAMPLE_CHUNKS

from sse_inspector.recording import (
    FORMAT_VERSION,
    REASON_USER_STOP,
    STATUS_COMPLETE,
    ChunkRecord,
    EndRecord,
    RecordingWriter,
    StartRecord,
    load_recording,
)


def _write_sample(tmp_path):
    path = tmp_path / "sample.jsonl"
    writer = RecordingWriter(path)
    writer.start(StartRecord(v=FORMAT_VERSION, mode="sse", http=200))
    writer.append_chunk(ChunkRecord(1, 180_000, PLAN_SAMPLE_CHUNKS[0].data))
    writer.append_chunk(ChunkRecord(2, 420_000, PLAN_SAMPLE_CHUNKS[1].data))
    writer.finish(EndRecord(t_us=3_420_000, reason=REASON_USER_STOP, count=2))
    return path


def test_write_then_read_back_two_events_and_user_stop(tmp_path):
    path = _write_sample(tmp_path)
    load = load_recording(path)
    assert load.status == STATUS_COMPLETE
    assert load.start is not None and load.start.v == 1
    assert load.chunk_count == 2
    assert load.end is not None
    assert load.end.reason == REASON_USER_STOP
    assert load.end.count == 2


def test_file_uses_jsonl_with_base64_and_no_secret_fields(tmp_path):
    path = _write_sample(tmp_path)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 4
    first = json.loads(lines[0])
    assert first == {"kind": "start", "v": 1, "mode": "sse", "http": 200, "unit": "us"}
    second = json.loads(lines[1])
    assert second["kind"] == "chunk" and second["seq"] == 1
    assert "b64" in second
    raw = path.read_text(encoding="utf-8")
    for forbidden in ("authorization", "api_key", "prompt", "messages"):
        assert forbidden not in raw.lower()


def test_temporary_file_is_renamed_only_after_end_record(tmp_path):
    path = tmp_path / "atomic.jsonl"
    writer = RecordingWriter(path)
    writer.start(StartRecord(v=FORMAT_VERSION, mode="sse"))
    writer.append_chunk(ChunkRecord(1, 1_000, b"data: A\n\n"))
    assert not path.exists()
    assert (tmp_path / "atomic.jsonl.tmp").exists()
    writer.finish(EndRecord(t_us=2_000, reason="completed", count=1))
    assert path.exists()
    assert not (tmp_path / "atomic.jsonl.tmp").exists()


def test_abort_removes_temporary_file(tmp_path):
    path = tmp_path / "aborted.jsonl"
    writer = RecordingWriter(path)
    writer.start(StartRecord(v=FORMAT_VERSION, mode="sse"))
    writer.append_chunk(ChunkRecord(1, 1_000, b"x"))
    writer.abort()
    assert not path.exists()
    assert not (tmp_path / "aborted.jsonl.tmp").exists()


def test_replay_file_gives_two_events_with_240ms_gap_and_user_stop(tmp_path):
    from sse_inspector.replay import replay_file

    path = _write_sample(tmp_path)
    result = replay_file(path)
    assert [e.data for e in result.events] == ["A", "B"]
    assert result.gap_us == 240_000
    assert result.load.end is not None
    assert result.load.end.reason == REASON_USER_STOP
