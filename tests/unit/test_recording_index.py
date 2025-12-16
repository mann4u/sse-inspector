"""按需载入与偏移索引：只按偏移读取需要的单行。"""

from __future__ import annotations

from fixtures.chunks import PLAN_SAMPLE_CHUNKS

from sse_inspector.recording import (
    FORMAT_VERSION,
    ChunkRecord,
    EndRecord,
    RecordingIndex,
    RecordingWriter,
    StartRecord,
)


def _write_sample(tmp_path):
    path = tmp_path / "sample.jsonl"
    writer = RecordingWriter(path)
    writer.start(StartRecord(v=FORMAT_VERSION, mode="sse", http=200))
    writer.append_chunk(ChunkRecord(1, 180_000, PLAN_SAMPLE_CHUNKS[0].data))
    writer.append_chunk(ChunkRecord(2, 420_000, PLAN_SAMPLE_CHUNKS[1].data))
    writer.finish(EndRecord(t_us=3_420_000, reason="user_stop", count=2))
    return path


def test_recording_index_reads_lines_on_demand(tmp_path):
    path = _write_sample(tmp_path)
    index = RecordingIndex.build(path)
    assert [e.kind for e in index.entries] == ["start", "chunk", "chunk", "end"]
    assert [e.seq for e in index.chunk_entries()] == [1, 2]
    first = index.chunk_entries()[0]
    assert index.read_line(first).startswith('{"kind":"chunk"')
    assert index.total_bytes == path.stat().st_size
