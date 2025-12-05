"""S07：序号跳跃、损坏末行、未知版本、缺结束记录与校验失败。"""

from __future__ import annotations

from fixtures.chunks import PLAN_SAMPLE_CHUNKS

from sse_inspector.recording import (
    FORMAT_VERSION,
    REASON_USER_STOP,
    STATUS_CORRUPT,
    STATUS_MISSING_END,
    STATUS_UNSUPPORTED_VERSION,
    ChunkRecord,
    EndRecord,
    RecordingWriter,
    StartRecord,
    encode_chunk,
    encode_end,
    encode_start,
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


def test_sequence_jump_reports_line_and_keeps_prefix(tmp_path):
    path = tmp_path / "jump.jsonl"
    path.write_text(
        "\n".join(
            [
                encode_start(StartRecord(v=1, mode="sse")),
                encode_chunk(ChunkRecord(1, 1_000, b"data: A\n\n")),
                encode_chunk(ChunkRecord(3, 2_000, b"data: B\n\n")),
                encode_end(EndRecord(t_us=3_000, reason="completed", count=2)),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    before = path.read_text(encoding="utf-8")
    load = load_recording(path)
    assert load.status == STATUS_CORRUPT
    assert load.error_line == 3
    assert "序号跳跃" in (load.message or "")
    assert load.chunk_count == 1
    assert path.read_text(encoding="utf-8") == before


def test_corrupt_last_line_reports_position_and_keeps_prefix(tmp_path):
    path = tmp_path / "corrupt.jsonl"
    path.write_text(
        "\n".join(
            [
                encode_start(StartRecord(v=1, mode="sse")),
                encode_chunk(ChunkRecord(1, 1_000, b"data: A\n\n")),
                '{"kind":"chunk","seq":2,"t":2000,"b64":"%%%not-base64',
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    before = path.read_text(encoding="utf-8")
    load = load_recording(path)
    assert load.status == STATUS_CORRUPT
    assert load.error_line == 3
    assert load.chunk_count == 1
    assert path.read_text(encoding="utf-8") == before


def test_unknown_version_is_reported_without_rewriting(tmp_path):
    path = tmp_path / "future.jsonl"
    path.write_text(
        encode_start(StartRecord(v=99, mode="sse")) + "\n", encoding="utf-8"
    )
    before = path.read_text(encoding="utf-8")
    load = load_recording(path)
    assert load.status == STATUS_UNSUPPORTED_VERSION
    assert load.error_line == 1
    assert "99" in (load.message or "")
    assert path.read_text(encoding="utf-8") == before


def test_missing_end_record_keeps_written_prefix(tmp_path):
    path = tmp_path / "missing_end.jsonl"
    path.write_text(
        "\n".join(
            [
                encode_start(StartRecord(v=1, mode="sse")),
                encode_chunk(ChunkRecord(1, 1_000, b"data: A\n\n")),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    load = load_recording(path)
    assert load.status == STATUS_MISSING_END
    assert load.chunk_count == 1
    assert load.end is None


def test_end_count_mismatch_is_corrupt(tmp_path):
    path = tmp_path / "count.jsonl"
    path.write_text(
        "\n".join(
            [
                encode_start(StartRecord(v=1, mode="sse")),
                encode_chunk(ChunkRecord(1, 1_000, b"data: A\n\n")),
                encode_end(EndRecord(t_us=2_000, reason="completed", count=5)),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    load = load_recording(path)
    assert load.status == STATUS_CORRUPT
    assert load.error_line == 3
    assert "不匹配" in (load.message or "")


def test_time_going_backwards_is_corrupt(tmp_path):
    path = tmp_path / "back.jsonl"
    path.write_text(
        "\n".join(
            [
                encode_start(StartRecord(v=1, mode="sse")),
                encode_chunk(ChunkRecord(1, 5_000, b"a")),
                encode_chunk(ChunkRecord(2, 1_000, b"b")),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    load = load_recording(path)
    assert load.status == STATUS_CORRUPT
    assert load.error_line == 3
