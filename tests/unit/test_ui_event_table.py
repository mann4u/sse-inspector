"""事件表：行内容、选中行移动与详情来源行。"""

from __future__ import annotations

from fixtures.chunks import PLAN_SAMPLE_CHUNKS

from sse_inspector.parsing import parse_chunks
from sse_inspector.ui.event_table import (
    build_rows,
    format_time_ms,
    move_selection,
    selection_detail_line,
    shorten,
)


def test_rows_show_relative_milliseconds_and_short_data():
    events, _, _ = parse_chunks(PLAN_SAMPLE_CHUNKS)
    rows = build_rows(events)
    assert [r.time_ms for r in rows] == [180, 420]
    assert [r.event for r in rows] == ["message", "message"]
    assert [r.data_preview for r in rows] == ["A", "B"]


def test_long_data_is_truncated_in_table():
    assert shorten("x" * 100, limit=10).endswith("…")
    assert len(shorten("x" * 100, limit=10)) == 10
    assert shorten("a\nb") == "a\\nb"
    assert format_time_ms(3420_000) == "3420 ms"


def test_arrow_keys_only_move_selection():
    assert move_selection(0, 1, 3) == 1
    assert move_selection(0, -1, 3) == 0
    assert move_selection(2, 1, 3) == 2
    assert move_selection(0, 1, 0) == 0


def test_detail_source_line_shows_chunk_range_and_gap():
    events, _, _ = parse_chunks(PLAN_SAMPLE_CHUNKS)
    line = selection_detail_line(events[1], "1-2", 240_000)
    assert "chunks 1-2" in line
    assert "Event gap: 240 ms" in line
