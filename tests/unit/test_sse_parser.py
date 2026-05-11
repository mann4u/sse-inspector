"""S01–S03：通用 SSE 增量解析的确定性用例。"""

from __future__ import annotations

from fixtures.chunks import (
    CJK_CHUNKS,
    CRLF_CHUNKS,
    CRLF_SPLIT_CHUNKS,
    MIXED_CHUNKS,
    MULTI_EVENT_CHUNKS,
    PLAN_SAMPLE_CHUNKS,
)

from sse_inspector.parsing import Chunk, parse_chunks


def test_plan_sample_two_events_with_240ms_gap():
    events, comments, residual = parse_chunks(PLAN_SAMPLE_CHUNKS)
    assert [e.data for e in events] == ["A", "B"]
    assert [e.index for e in events] == [0, 1]
    assert [e.source.t_us for e in events] == [180_000, 420_000]
    assert events[1].source.t_us - events[0].source.t_us == 240_000
    assert residual.fields == ()
    assert comments == []


def test_plan_sample_byte_ranges_cover_source():
    events, _, _ = parse_chunks(PLAN_SAMPLE_CHUNKS)
    assert (events[0].source.start_offset, events[0].source.end_offset) == (0, 9)
    assert (events[1].source.start_offset, events[1].source.end_offset) == (9, 18)
    assert events[0].source.seq_start == events[0].source.seq_end == 1
    # 事件 B 的起始 "dat" 来自第 1 块，补齐部分来自第 2 块。
    assert events[1].source.seq_start == 1 and events[1].source.seq_end == 2


def test_s01_cjk_split_across_chunks():
    events, _, _ = parse_chunks(CJK_CHUNKS)
    assert len(events) == 1
    assert events[0].data == "你"
    assert events[0].source.seq_start == 1 and events[0].source.seq_end == 2


def test_s01_crlf_split_between_cr_and_lf():
    events, _, _ = parse_chunks(CRLF_CHUNKS)
    assert [e.data for e in events] == ["A", "B"]


def test_s01_crlf_split_after_cr_before_blank_line():
    events, _, _ = parse_chunks(CRLF_SPLIT_CHUNKS)
    assert [e.data for e in events] == ["A", "B"]


def test_s01_lone_cr_line_endings():
    events, _, _ = parse_chunks([Chunk(1, 1_000, b"data: A\r\rdata: B\r\r")])
    assert [e.data for e in events] == ["A", "B"]


def test_s01_lone_cr_multiline_data():
    events, _, _ = parse_chunks([Chunk(1, 1_000, b"data: A\rdata: B\r\r")])
    assert [e.data for e in events] == ["A\nB"]


def test_s01_leading_bom_is_stripped():
    events, _, _ = parse_chunks([Chunk(1, 1_000, b"\xef\xbb\xbfdata: A\n\n")])
    assert [e.data for e in events] == ["A"]


def test_s02_multiline_data_empty_data_and_heartbeat():
    events, comments, _ = parse_chunks(MIXED_CHUNKS)
    assert [e.data for e in events] == ["line1\nline2", "", ""]
    assert [c.text for c in comments] == ["keep-alive"]
    assert len(events) == 3
    # data 字段不带冒号、只有字段名时视为空值。
    assert events[2].data == ""


def test_s02_event_id_and_retry_fields():
    raw = b"id: 42\nretry: 1500\nevent: ping\ndata: x\n\n"
    events, _, _ = parse_chunks([Chunk(1, 1_000, raw)])
    assert events[0].event == "ping"
    assert events[0].id == "42"
    assert events[0].data == "x"
    # id 跨事件保留，event 与 data 在分发后重置。
    events2, _, _ = parse_chunks([Chunk(1, 1_000, raw + b"data: y\n\n")])
    assert events2[1].id == "42"
    assert events2[1].event == "message"


def test_s02_invalid_retry_and_nul_in_id_are_ignored():
    raw = b"retry: 12x\nid: a\x00b\ndata: x\n\n"
    events, _, _ = parse_chunks([Chunk(1, 1_000, raw)])
    assert len(events) == 1
    assert events[0].id is None


def test_s03_residual_without_trailing_blank_line():
    events, _, residual = parse_chunks([Chunk(1, 1_000, b"data: A\n\ndata: par")])
    assert [e.data for e in events] == ["A"]
    assert residual.fields == ()
    assert residual.partial_line == "data: par"
    assert residual.start_offset == 9 and residual.end_offset == 18
    assert residual.text == "data: par"


def test_s03_multi_event_same_chunk_same_timestamp():
    events, _, _ = parse_chunks(MULTI_EVENT_CHUNKS)
    assert [e.data for e in events] == ["A", "B"]
    assert events[0].source.t_us == events[1].source.t_us == 180_000


def test_source_seq_tracks_chunks_across_two_hundred_chunks():
    from sse_inspector.parsing import SSEParser

    parser = SSEParser()
    for i in range(1, 201):
        parser.feed(Chunk(i, i * 1_000, f"data: {i}\n\n".encode()))
    events = parser.events
    assert [e.data for e in events] == [str(i) for i in range(1, 201)]
    # 每个事件的来源块序号指向覆盖其起始字节的块。
    assert [e.source.seq_start for e in events] == list(range(1, 201))
    assert [e.source.seq_end for e in events] == list(range(1, 201))
