"""心跳只更新最近收包时间，不更新首段正文或最近正文时间；三类时间统计。"""

from __future__ import annotations

from sse_inspector.diagnostics import (
    compute_timing,
    heartbeat_updates_last_receive_only,
)
from sse_inspector.parsing import Chunk, parse_chunks


def test_heartbeat_updates_last_receive_only():
    last_receive, first_body, last_body = heartbeat_updates_last_receive_only(
        last_receive_us=100_000,
        first_body_text_us=50_000,
        last_body_text_us=90_000,
        heartbeat_t_us=200_000,
    )
    assert last_receive == 200_000
    assert first_body == 50_000
    assert last_body == 90_000


def test_compute_timing_reports_gap_stall_and_tail():
    chunks = [
        Chunk(1, 100_000, b"data: A\n\n"),
        Chunk(2, 400_000, b"data: B\n\n"),
    ]
    events, _, _ = parse_chunks(chunks)
    report = compute_timing(
        chunks,
        events,
        end_t_us=1_000_000,
        receive_times_us=[100_000, 400_000],
        body_text_times_us=[100_000, 350_000],
    )
    assert report.max_chunk_gap_us == 300_000
    assert report.body_stall_us == 250_000
    assert report.tail_after_last_chunk_us == 600_000
    text = "\n".join(report.lines())
    assert "最长块间隔：300 ms" in text
    assert "正文停顿：250 ms" in text
    assert "最后一块到连接结束：600 ms" in text


def test_compute_timing_without_timestamps_shows_nothing():
    chunks = [Chunk(1, 0, b"data: A\n\n"), Chunk(2, 0, b"data: B\n\n")]
    report = compute_timing(chunks)
    assert report.max_chunk_gap_us == 0
    assert report.body_stall_us is None
