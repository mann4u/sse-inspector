"""S04–S05：Chat Completions 事件分类与增量拼接。"""

from __future__ import annotations

from fixtures.chunks import (
    PLAIN_SSE_CHUNKS,
    TOOL_CALL_CHUNKS,
    TOOL_CALL_PARTIAL_CHUNKS,
    TRUNCATED_CHUNKS,
)

from sse_inspector.parsing import parse_chunks
from sse_inspector.protocols.chat import (
    CONTENT,
    DONE,
    ERROR,
    FINISH,
    REASONING,
    USAGE,
    ChatAssembler,
    classify_event,
)


def _assemble(chunks):
    events, _, _ = parse_chunks(chunks)
    asm = ChatAssembler()
    for event in events:
        asm.feed_event(event)
    return events, asm


def test_s04_interleaved_tool_calls_grouped_independently():
    events, asm = _assemble(TOOL_CALL_CHUNKS)
    assert len(events) == 4
    parts = asm.ordered_tool_calls()
    assert [(p.choice_index, p.tool_index) for p in parts] == [(1, 0), (1, 1)]
    assert parts[0].call_id == "call_sh"
    assert parts[0].name == "get_weather"
    assert parts[0].arguments == '{"city":"Shanghai"}'
    assert parts[0].event_indices == [0, 2]
    assert parts[1].call_id == "call_ty"
    assert parts[1].name == "get_timezone"
    assert parts[1].arguments == '{"city":"Tokyo","tz":"Asia/Tokyo"}'
    assert parts[1].event_indices == [1, 3]
    assert asm.errors == []


def test_s04_only_first_three_events_first_group_parseable_second_incomplete():
    _, asm = _assemble(TOOL_CALL_PARTIAL_CHUNKS)
    parts = asm.ordered_tool_calls()
    assert parts[0].arguments_state() == "ok"
    assert parts[1].arguments_state() == "incomplete"
    outcome = asm.outcome()
    assert outcome.done_seen is False
    assert outcome.status == "tool_call"
    assert asm.errors == []


def test_s04_incomplete_is_not_reported_as_json_error_before_end():
    _, asm = _assemble(TOOL_CALL_PARTIAL_CHUNKS)
    assert asm.errors == []
    states = asm.tool_call_states(end_confirmed=False)
    assert states == ["ok", "incomplete"]


def test_s04_missing_tool_index_is_not_guessed():
    raw = (
        b'data: {"choices":[{"index":0,"delta":{"tool_calls":'
        b'[{"id":"c1","function":{"name":"f","arguments":"{}"}}]}}]}\n\n'
    )
    from sse_inspector.parsing import Chunk

    events, _, _ = parse_chunks([Chunk(1, 1_000, raw)])
    fragments = classify_event(events[0])
    assert [f.kind for f in fragments] == ["unknown"]
    assert "index" in (fragments[0].error or "")


def test_s05_length_truncation_then_done_shows_truncated_and_done():
    _, asm = _assemble(TRUNCATED_CHUNKS)
    outcome = asm.outcome()
    assert outcome.done_seen is True
    assert outcome.truncated is True
    assert outcome.status == "length"
    assert asm.contents[0].text == "前半"
    assert asm.finish_reasons == {0: "length"}


def test_s05_plain_sse_normal_close_does_not_require_done():
    events, _, _ = parse_chunks(PLAIN_SSE_CHUNKS)
    asm = ChatAssembler()
    for event in events:
        asm.feed_event(event)
    # 普通 SSE 的数据不是 Chat JSON 对象，记为无法分类，但不报缺 [DONE]。
    assert len(asm.errors) == 2
    assert asm.done_seen is False
    outcome = asm.outcome()
    assert outcome.status != "missing_done"
    assert outcome.status == "unknown"


def test_content_reasoning_and_usage_classified_separately():
    from fixtures.chunks import _sse

    from sse_inspector.parsing import Chunk

    chunks = [
        Chunk(1, 100_000, _sse({"choices": [{"index": 0, "delta": {"content": "A"}}]})),
        Chunk(
            2,
            200_000,
            _sse({"choices": [{"index": 0, "delta": {"reasoning_content": "思"}}]}),
        ),
        Chunk(3, 300_000, _sse({"choices": [], "usage": {"total_tokens": 9}})),
        Chunk(
            4,
            400_000,
            _sse({"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}),
        ),
        Chunk(5, 500_000, b"data: [DONE]\n\n"),
    ]
    events, _, _ = parse_chunks(chunks)
    kinds = [f.kind for e in events for f in classify_event(e)]
    assert kinds == [CONTENT, REASONING, USAGE, FINISH, DONE]
    _, asm = _assemble(chunks)
    assert asm.contents[0].text == "A"
    assert asm.reasonings[0].text == "思"
    assert asm.usage[0][1]["total_tokens"] == 9
    assert asm.outcome().status == "normal"


def test_invalid_json_event_reports_error_and_continues():
    from fixtures.chunks import _sse

    from sse_inspector.parsing import Chunk

    chunks = [
        Chunk(1, 100_000, b"data: {not json\n\n"),
        Chunk(
            2, 200_000, _sse({"choices": [{"index": 0, "delta": {"content": "ok"}}]})
        ),
    ]
    events, _, _ = parse_chunks(chunks)
    assert classify_event(events[0])[0].kind == ERROR
    _, asm = _assemble(chunks)
    assert len(asm.errors) == 1
    assert asm.errors[0].event_index == 0
    assert asm.contents[0].text == "ok"


def test_tool_call_fragments_keep_source_event_indices():
    _, asm = _assemble(TOOL_CALL_CHUNKS)
    parts = asm.ordered_tool_calls()
    assert parts[0].event_indices == [0, 2]
    assert parts[1].event_indices == [1, 3]
    assert [p.arguments_state() for p in parts] == ["ok", "ok"]
