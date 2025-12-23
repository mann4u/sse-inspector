"""S07 验收：序号跳跃、损坏末行、未知版本三类定位，且原文件不改写。"""

from __future__ import annotations

from sse_inspector.recording import (
    STATUS_CORRUPT,
    STATUS_UNSUPPORTED_VERSION,
    ChunkRecord,
    EndRecord,
    StartRecord,
    encode_chunk,
    encode_end,
    encode_start,
    load_recording,
)
from sse_inspector.replay import replay_file


def _base_lines() -> list[str]:
    return [
        encode_start(StartRecord(v=1, mode="sse")),
        encode_chunk(ChunkRecord(1, 1_000, b"data: A\n\n")),
        encode_chunk(ChunkRecord(2, 2_000, b"data: B\n\n")),
        encode_end(EndRecord(t_us=3_000, reason="completed", count=2)),
    ]


def test_s07_sequence_jump_prefix_can_be_replayed(tmp_path):
    path = tmp_path / "jump.jsonl"
    lines = _base_lines()
    lines[2] = encode_chunk(ChunkRecord(9, 2_000, b"data: B\n\n"))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    before = path.read_text(encoding="utf-8")

    result = replay_file(path)
    assert result.load.status == STATUS_CORRUPT
    assert result.load.error_line == 3
    # 仅回放可靠连续前缀：第一条事件可见，第二条不计入。
    assert [e.data for e in result.events] == ["A"]
    assert path.read_text(encoding="utf-8") == before


def test_s07_corrupt_last_line_prefix_can_be_replayed(tmp_path):
    path = tmp_path / "corrupt.jsonl"
    lines = _base_lines()[:2] + ['{"kind":"chunk","seq":2,"t":2000']
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    before = path.read_text(encoding="utf-8")

    result = replay_file(path)
    assert result.load.status == STATUS_CORRUPT
    assert result.load.error_line == 3
    assert [e.data for e in result.events] == ["A"]
    assert path.read_text(encoding="utf-8") == before


def test_s07_unknown_version_is_located(tmp_path):
    path = tmp_path / "future.jsonl"
    path.write_text(encode_start(StartRecord(v=2, mode="sse")) + "\n", encoding="utf-8")
    before = path.read_text(encoding="utf-8")

    load = load_recording(path)
    assert load.status == STATUS_UNSUPPORTED_VERSION
    assert load.error_line == 1
    assert path.read_text(encoding="utf-8") == before
