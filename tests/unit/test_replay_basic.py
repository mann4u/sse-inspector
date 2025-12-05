"""离线回放与在线解析结果比较（事件级别）。"""

from __future__ import annotations

from fixtures.chunks import PLAN_SAMPLE_CHUNKS

from sse_inspector.parsing import parse_chunks
from sse_inspector.recording import (
    FORMAT_VERSION,
    ChunkRecord,
    EndRecord,
    RecordingWriter,
    StartRecord,
    load_recording,
)
from sse_inspector.replay import compare_online_offline, replay_chunks


def test_replay_chunks_uses_same_parser_as_online():
    online_events, _, _ = parse_chunks(PLAN_SAMPLE_CHUNKS)
    replayed = replay_chunks(list(PLAN_SAMPLE_CHUNKS))
    assert [(e.index, e.data, e.source) for e in online_events] == [
        (e.index, e.data, e.source) for e in replayed.events
    ]


def test_online_and_offline_results_match_at_event_level(tmp_path):
    path = tmp_path / "sample.jsonl"
    writer = RecordingWriter(path)
    writer.start(StartRecord(v=FORMAT_VERSION, mode="sse", http=200))
    writer.append_chunk(ChunkRecord(1, 180_000, PLAN_SAMPLE_CHUNKS[0].data))
    writer.append_chunk(ChunkRecord(2, 420_000, PLAN_SAMPLE_CHUNKS[1].data))
    writer.finish(EndRecord(t_us=3_420_000, reason="user_stop", count=2))
    load = load_recording(path)
    assert compare_online_offline(PLAN_SAMPLE_CHUNKS, load) == []
