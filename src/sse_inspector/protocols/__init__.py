"""协议层：Chat Completions 事件分类与增量拼接。"""

from .chat import (
    CONTENT,
    DONE,
    ERROR,
    FINISH,
    REASONING,
    TOOL_CALL,
    UNKNOWN,
    USAGE,
    ChatAssembler,
    ChatFragment,
    ChatOutcome,
    ToolCallPart,
    classify_event,
)

__all__ = [
    "CONTENT",
    "DONE",
    "ERROR",
    "FINISH",
    "REASONING",
    "TOOL_CALL",
    "UNKNOWN",
    "USAGE",
    "ChatAssembler",
    "ChatFragment",
    "ChatOutcome",
    "ToolCallPart",
    "classify_event",
]
