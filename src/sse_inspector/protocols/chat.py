"""Chat Completions 流式事件分类与增量拼接。

先分事件，再读 JSON：把 `[DONE]`、正文、推理字段、用量、工具调用和每个
候选项的结束原因分开记录。正文与推理按候选编号累积；工具参数按
`choice.index` 与 `tool_call.index` 分组。无法确定归属时不猜测拼接。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from ..parsing.models import SSEEvent

# 片段类型
DONE = "done"
CONTENT = "content"
REASONING = "reasoning"
TOOL_CALL = "tool_call"
FINISH = "finish"
USAGE = "usage"
UNKNOWN = "unknown"
ERROR = "error"


@dataclass(frozen=True)
class ChatFragment:
    """从一个 SSE 事件中分类出的一个片段。"""

    event_index: int
    kind: str
    choice_index: int | None = None
    tool_index: int | None = None
    call_id: str | None = None
    name: str | None = None
    text: str | None = None
    arguments: str | None = None
    finish_reason: str | None = None
    payload: dict | None = None
    raw: str = ""
    error: str | None = None


@dataclass
class TextPart:
    """按候选编号累积的正文或推理内容。"""

    choice_index: int
    text: str = ""
    event_indices: list[int] = field(default_factory=list)


@dataclass
class ToolCallPart:
    """一组工具调用的参数拼接状态。"""

    choice_index: int
    tool_index: int
    call_id: str | None = None
    name: str | None = None
    arguments: str = ""
    event_indices: list[int] = field(default_factory=list)

    def arguments_state(self, end_confirmed: bool = False) -> str:
        """参数拼接状态：ok / incomplete / invalid。"""
        if self.arguments == "":
            return "invalid" if end_confirmed else "incomplete"
        try:
            json.loads(self.arguments)
        except json.JSONDecodeError:
            return "invalid" if end_confirmed else "incomplete"
        return "ok"


@dataclass(frozen=True)
class ChatOutcome:
    """模型响应层面的结论（与文件、网络状态分开）。"""

    status: str  # normal / length / tool_call / missing_done / unknown
    done_seen: bool
    truncated: bool
    finish_reasons: dict[int, str]


def classify_event(event: SSEEvent) -> list[ChatFragment]:
    """把一个 SSE 事件拆成一个或多个分类片段。解析出错不抛异常。"""
    data = event.data.strip()
    if data == "[DONE]":
        return [ChatFragment(event_index=event.index, kind=DONE, raw=event.data)]
    try:
        payload = json.loads(event.data)
    except json.JSONDecodeError as exc:
        return [
            ChatFragment(
                event_index=event.index,
                kind=ERROR,
                raw=event.data,
                error=f"JSON 解析失败：{exc.msg}",
            )
        ]
    if not isinstance(payload, dict):
        return [
            ChatFragment(
                event_index=event.index,
                kind=ERROR,
                raw=event.data,
                error="事件内容不是 JSON 对象",
            )
        ]

    fragments: list[ChatFragment] = []
    raw = event.data

    usage = payload.get("usage")
    if isinstance(usage, dict):
        fragments.append(
            ChatFragment(
                event_index=event.index,
                kind=USAGE,
                payload=usage,
                raw=raw,
            )
        )

    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        if not fragments:
            fragments.append(
                ChatFragment(
                    event_index=event.index,
                    kind=UNKNOWN,
                    payload=payload,
                    raw=raw,
                )
            )
        return fragments

    for choice in choices:
        if not isinstance(choice, dict):
            continue
        choice_index = choice.get("index")
        if not isinstance(choice_index, int):
            fragments.append(
                ChatFragment(
                    event_index=event.index,
                    kind=UNKNOWN,
                    payload=choice,
                    raw=raw,
                    error="候选项缺少 index，无法确定归属",
                )
            )
            continue

        delta = choice.get("delta")
        if isinstance(delta, dict):
            content = delta.get("content")
            if isinstance(content, str) and content != "":
                fragments.append(
                    ChatFragment(
                        event_index=event.index,
                        kind=CONTENT,
                        choice_index=choice_index,
                        text=content,
                        raw=raw,
                    )
                )
            reasoning = delta.get("reasoning_content")
            if reasoning is None:
                reasoning = delta.get("reasoning")
            if isinstance(reasoning, str) and reasoning != "":
                fragments.append(
                    ChatFragment(
                        event_index=event.index,
                        kind=REASONING,
                        choice_index=choice_index,
                        text=reasoning,
                        raw=raw,
                    )
                )
            tool_calls = delta.get("tool_calls")
            if isinstance(tool_calls, list):
                fragments.extend(
                    _classify_tool_calls(event.index, choice_index, tool_calls, raw)
                )

        finish_reason = choice.get("finish_reason")
        if isinstance(finish_reason, str) and finish_reason:
            fragments.append(
                ChatFragment(
                    event_index=event.index,
                    kind=FINISH,
                    choice_index=choice_index,
                    finish_reason=finish_reason,
                    raw=raw,
                )
            )

    if not fragments:
        fragments.append(
            ChatFragment(
                event_index=event.index,
                kind=UNKNOWN,
                payload=payload,
                raw=raw,
            )
        )
    return fragments


def _classify_tool_calls(
    event_index: int, choice_index: int, tool_calls: list, raw: str
) -> list[ChatFragment]:
    out: list[ChatFragment] = []
    for call in tool_calls:
        if not isinstance(call, dict):
            continue
        tool_index = call.get("index")
        if not isinstance(tool_index, int):
            # 无法确定归属时不猜测拼接。
            out.append(
                ChatFragment(
                    event_index=event_index,
                    kind=UNKNOWN,
                    payload=call,
                    raw=raw,
                    error="工具调用片段缺少 index，无法确定归属",
                )
            )
            continue
        function = call.get("function")
        name = None
        arguments = None
        if isinstance(function, dict):
            if isinstance(function.get("name"), str) and function["name"]:
                name = function["name"]
            if isinstance(function.get("arguments"), str):
                arguments = function["arguments"]
        out.append(
            ChatFragment(
                event_index=event_index,
                kind=TOOL_CALL,
                choice_index=choice_index,
                tool_index=tool_index,
                call_id=call.get("id") if isinstance(call.get("id"), str) else None,
                name=name,
                arguments=arguments,
                raw=raw,
            )
        )
    return out


class ChatAssembler:
    """累积 Chat Completions 片段，给出拼接结果与模型响应状态。"""

    def __init__(self) -> None:
        self.contents: dict[int, TextPart] = {}
        self.reasonings: dict[int, TextPart] = {}
        self.tool_calls: dict[tuple[int, int], ToolCallPart] = {}
        self.finish_reasons: dict[int, str] = {}
        self.usage: list[tuple[int, dict]] = []
        self.unclassified: list[ChatFragment] = []
        self.errors: list[ChatFragment] = []
        self.done_seen = False
        self.done_event_index: int | None = None

    def feed_event(self, event: SSEEvent) -> list[ChatFragment]:
        fragments = classify_event(event)
        for fragment in fragments:
            self.feed_fragment(fragment)
        return fragments

    def feed_fragment(self, fragment: ChatFragment) -> None:
        if fragment.kind == DONE:
            self.done_seen = True
            self.done_event_index = fragment.event_index
        elif fragment.kind == CONTENT:
            self._append_text(self.contents, fragment)
        elif fragment.kind == REASONING:
            self._append_text(self.reasonings, fragment)
        elif fragment.kind == TOOL_CALL:
            self._append_tool_call(fragment)
        elif fragment.kind == FINISH:
            if fragment.choice_index is not None and fragment.finish_reason:
                self.finish_reasons[fragment.choice_index] = fragment.finish_reason
        elif fragment.kind == USAGE:
            self.usage.append((fragment.event_index, fragment.payload or {}))
        elif fragment.kind == ERROR:
            self.errors.append(fragment)
        else:
            self.unclassified.append(fragment)

    def _append_text(self, target: dict[int, TextPart], fragment: ChatFragment) -> None:
        choice_index = fragment.choice_index
        if choice_index is None or fragment.text is None:
            return
        part = target.get(choice_index)
        if part is None:
            part = TextPart(choice_index=choice_index)
            target[choice_index] = part
        part.text += fragment.text
        if fragment.event_index not in part.event_indices:
            part.event_indices.append(fragment.event_index)

    def _append_tool_call(self, fragment: ChatFragment) -> None:
        choice_index = fragment.choice_index
        tool_index = fragment.tool_index
        if choice_index is None or tool_index is None:
            return
        key = (choice_index, tool_index)
        part = self.tool_calls.get(key)
        if part is None:
            part = ToolCallPart(choice_index=choice_index, tool_index=tool_index)
            self.tool_calls[key] = part
        if fragment.call_id and part.call_id is None:
            part.call_id = fragment.call_id
        if fragment.name and part.name is None:
            part.name = fragment.name
        if fragment.arguments is not None:
            part.arguments += fragment.arguments
        if fragment.event_index not in part.event_indices:
            part.event_indices.append(fragment.event_index)

    def ordered_tool_calls(self) -> list[ToolCallPart]:
        return [self.tool_calls[key] for key in sorted(self.tool_calls)]

    def outcome(self, end_confirmed: bool | None = None) -> ChatOutcome:
        """模型响应层面的结论。未明确结束时，不把未收齐判成格式错误。"""
        if end_confirmed is None:
            end_confirmed = self.done_seen
        truncated = any(reason == "length" for reason in self.finish_reasons.values())
        has_tool_call = bool(self.tool_calls)
        if truncated:
            status = "length"
        elif has_tool_call:
            status = "tool_call"
        elif self.finish_reasons and not truncated:
            status = "normal" if self.done_seen else "missing_done"
        elif self.done_seen:
            status = "normal"
        else:
            status = "unknown"
        return ChatOutcome(
            status=status,
            done_seen=self.done_seen,
            truncated=truncated,
            finish_reasons=dict(self.finish_reasons),
        )

    def tool_call_states(self, end_confirmed: bool | None = None) -> list[str]:
        if end_confirmed is None:
            end_confirmed = self.done_seen
        return [
            part.arguments_state(end_confirmed) for part in self.ordered_tool_calls()
        ]
