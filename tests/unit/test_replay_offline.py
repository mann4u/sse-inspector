"""S08：无网络、无密钥和原请求文件时回放，网络请求数为零。"""

from __future__ import annotations

import socket

from fixtures.chunks import TOOL_CALL_CHUNKS

from sse_inspector.parsing import parse_chunks
from sse_inspector.protocols.chat import ChatAssembler
from sse_inspector.recording import (
    FORMAT_VERSION,
    ChunkRecord,
    EndRecord,
    RecordingWriter,
    StartRecord,
)
from sse_inspector.replay import replay_file


def _write_sample(tmp_path):
    path = tmp_path / "sample.jsonl"
    writer = RecordingWriter(path)
    writer.start(StartRecord(v=FORMAT_VERSION, mode="sse", http=200))
    writer.append_chunk(ChunkRecord(1, 180_000, b"data: A\n\ndat"))
    writer.append_chunk(ChunkRecord(2, 420_000, b"a: B\n\n"))
    writer.finish(EndRecord(t_us=3_420_000, reason="user_stop", count=2))
    return path


def test_s08_offline_replay_makes_zero_network_requests(tmp_path, monkeypatch):
    path = _write_sample(tmp_path)
    calls: list[str] = []

    def guard(*args, **kwargs):
        calls.append("network")
        raise AssertionError("回放不应发起网络请求")

    monkeypatch.setattr(socket, "socket", guard)
    monkeypatch.setattr(socket, "create_connection", guard)
    result = replay_file(path)
    assert calls == []
    assert [e.data for e in result.events] == ["A", "B"]


def test_s08_chat_mode_replay_matches_online_assembly(tmp_path):
    path = tmp_path / "chat.jsonl"
    writer = RecordingWriter(path)
    writer.start(StartRecord(v=1, mode="chat", http=200))
    for chunk in TOOL_CALL_CHUNKS:
        writer.append_chunk(ChunkRecord(chunk.seq, chunk.t_us, chunk.data))
    writer.finish(EndRecord(t_us=500_000, reason="completed", count=4))

    online_events, _, _ = parse_chunks(TOOL_CALL_CHUNKS)
    online = ChatAssembler()
    for event in online_events:
        online.feed_event(event)

    offline = replay_file(path)
    assert offline.chat is not None
    assert [(p.tool_index, p.arguments) for p in offline.chat.ordered_tool_calls()] == [
        (p.tool_index, p.arguments) for p in online.ordered_tool_calls()
    ]
    assert offline.chat.outcome().status == online.outcome().status


def test_s08_replay_order_and_offsets_preserved(tmp_path):
    path = _write_sample(tmp_path)
    result = replay_file(path)
    assert [e.index for e in result.events] == [0, 1]
    assert [e.source.t_us for e in result.events] == [180_000, 420_000]
    assert [e.data for e in result.events] == ["A", "B"]
