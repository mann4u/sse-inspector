"""详情面板：原文、拼接结果与异常原因。"""

from __future__ import annotations

from dataclasses import dataclass

from ..parsing import Residual, SSEEvent
from ..protocols.chat import ChatAssembler, ChatOutcome

STATE_NORMAL = "正常"
STATE_LENGTH = "长度截断"
STATE_TOOL_CALL = "工具调用"
STATE_MISSING_DONE = "缺少预期标记"
STATE_UNKNOWN = "未知"


@dataclass(frozen=True)
class DetailView:
    raw: str
    source_line: str
    time_line: str
    assembly_lines: tuple[str, ...]
    reason_lines: tuple[str, ...]
    residual_line: str = ""

    def text(self) -> str:
        lines = [self.source_line, self.time_line, "Raw:", self.raw]
        if self.assembly_lines:
            lines.append("Assembly:")
            lines.extend(self.assembly_lines)
        if self.reason_lines:
            lines.append("Reason:")
            lines.extend(self.reason_lines)
        if self.residual_line:
            lines.append(self.residual_line)
        return "\n".join(lines)


def outcome_label(outcome: ChatOutcome) -> str:
    mapping = {
        "normal": STATE_NORMAL,
        "length": STATE_LENGTH,
        "tool_call": STATE_TOOL_CALL,
        "missing_done": STATE_MISSING_DONE,
        "unknown": STATE_UNKNOWN,
    }
    return mapping.get(outcome.status, outcome.status)


def build_detail(
    event: SSEEvent,
    chunk_range: str,
    gap_us: int | None,
    chat: ChatAssembler | None = None,
    residual: Residual | None = None,
) -> DetailView:
    """构造详情：原文 + 拼接结果 + 异常原因。"""
    source = f"Source: chunks {chunk_range}"
    if gap_us is not None:
        source += f"     Event gap: {gap_us // 1000} ms"
    time_line = f"Time: {event.source.t_us // 1000} ms    Event: {event.event}"
    assembly: list[str] = []
    reason: list[str] = []
    if chat is not None:
        end_confirmed = chat.done_seen or bool(chat.finish_reasons)
        for part in chat.ordered_tool_calls():
            assembly.append(
                f"Tool[{part.choice_index}.{part.tool_index}] "
                f"{part.name or '?'} {part.arguments} "
                f"({part.arguments_state(end_confirmed)})"
            )
        for part in chat.contents.values():
            assembly.append(f"Content[{part.choice_index}]: {part.text}")
        for part in chat.reasonings.values():
            assembly.append(f"Reasoning[{part.choice_index}]: {part.text}")
        outcome = chat.outcome()
        reason.append(f"模型响应：{outcome_label(outcome)}")
        if outcome.truncated:
            reason.append("传输已结束，正文被截断")
        for err in chat.errors:
            reason.append(f"事件 {err.event_index}：{err.error or '解析错误'}")
        for un in chat.unclassified:
            reason.append(
                f"事件 {un.event_index}：无法分类"
                + (f"（{un.error}）" if un.error else "")
            )
    residual_line = ""
    if residual is not None and residual.text:
        residual_line = f"Residual（未完整）：{residual.text}"
    return DetailView(
        raw=event.data,
        source_line=source,
        time_line=time_line,
        assembly_lines=tuple(assembly),
        reason_lines=tuple(reason),
        residual_line=residual_line,
    )


def detail_view_for_index(
    events: list[SSEEvent],
    index: int,
    chat: ChatAssembler | None = None,
    residual: Residual | None = None,
) -> DetailView | None:
    if not events or index < 0 or index >= len(events):
        return None
    event = events[index]
    gap = None
    if index > 0:
        gap = event.source.t_us - events[index - 1].source.t_us
    chunk_range = f"{event.source.seq_start}-{event.source.seq_end}"
    return build_detail(event, chunk_range, gap, chat=chat, residual=residual)
