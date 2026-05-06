"""详情面板：原文、拼接结果、异常原因与残片。"""

from __future__ import annotations

from fixtures.chunks import (
    PLAN_SAMPLE_CHUNKS,
    TOOL_CALL_CHUNKS,
    TOOL_CALL_PARTIAL_CHUNKS,
    TRUNCATED_CHUNKS,
)

from sse_inspector.parsing import parse_chunks
from sse_inspector.protocols.chat import ChatAssembler
from sse_inspector.ui.detail_panel import (
    STATE_LENGTH,
    detail_view_for_index,
    outcome_label,
)


def _assemble(chunks):
    events, _, residual = parse_chunks(chunks)
    asm = ChatAssembler()
    for e in events:
        asm.feed_event(e)
    return events, asm, residual


def test_detail_shows_raw_source_and_gap():
    events, _, _ = parse_chunks(PLAN_SAMPLE_CHUNKS)
    view = detail_view_for_index(events, 1)
    assert view is not None
    text = view.text()
    assert "Source: chunks 1-2" in text
    assert "Event gap: 240 ms" in text
    assert "Raw:" in text
    assert "B" in text


def test_detail_shows_tool_assembly_and_states():
    events, asm, _ = _assemble(TOOL_CALL_CHUNKS)
    view = detail_view_for_index(events, 0, chat=asm)
    assert view is not None
    text = view.text()
    assert "Tool[1.0] get_weather" in text
    assert '{"city":"Shanghai"}' in text
    assert "(ok)" in text
    assert "模型响应：工具调用" in text


def test_partial_tool_call_is_not_reported_as_json_error():
    events, asm, _ = _assemble(TOOL_CALL_PARTIAL_CHUNKS)
    view = detail_view_for_index(events, 2, chat=asm)
    assert view is not None
    text = view.text()
    assert "incomplete" in text
    assert "JSON 解析失败" not in text


def test_truncated_outcome_shows_transport_ended():
    events, asm, _ = _assemble(TRUNCATED_CHUNKS)
    view = detail_view_for_index(events, 0, chat=asm)
    assert view is not None
    text = view.text()
    assert STATE_LENGTH in text
    assert "传输已结束，正文被截断" in text


def test_normal_outcome_label():
    _events, asm, _ = _assemble(TRUNCATED_CHUNKS)
    assert outcome_label(asm.outcome()) == STATE_LENGTH


def test_residual_line_is_visible():
    events, _, residual = parse_chunks(
        [
            __import__("sse_inspector.parsing", fromlist=["Chunk"]).Chunk(
                1, 1000, b"data: A\n\ndata: par"
            )
        ]
    )
    view = detail_view_for_index(events, 0, residual=residual)
    assert view is not None
    assert "Residual（未完整）：data: par" in view.text()
