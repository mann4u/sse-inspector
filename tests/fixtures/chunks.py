"""合成字节块与预期事件列表（v0.1 固定样例）。

覆盖：跨块中文字符、多事件同块、交错工具调用、半段断流、
CRLF / CR / BOM、注释心跳、空 data、多行 data 与末尾缺分隔空行。
"""

from __future__ import annotations

import json

from sse_inspector.parsing import Chunk

# 用于验证录制与日志不出现请求内容的合成标记
SYNTHETIC_MARKER = "SYNTHETIC_MARKER_7f3a"


def _sse(payload: dict) -> bytes:
    return b"data: " + json.dumps(payload, ensure_ascii=False).encode() + b"\n\n"


def _tool_delta(
    choice_index: int,
    tool_index: int,
    call_id: str | None,
    name: str | None,
    arguments: str,
) -> dict:
    call: dict = {"index": tool_index, "function": {"arguments": arguments}}
    if call_id is not None:
        call["id"] = call_id
    if name is not None:
        call["function"]["name"] = name
    return {"choices": [{"index": choice_index, "delta": {"tool_calls": [call]}}]}


# 第 01 节样例：180ms 收到完整事件 A 与下一行开头的 "dat"；420ms 补齐 "a: B"。
PLAN_SAMPLE_CHUNKS: list[Chunk] = [
    Chunk(seq=1, t_us=180_000, data=b"data: A\n\ndat"),
    Chunk(seq=2, t_us=420_000, data=b"a: B\n\n"),
]

# 跨块中文字符：把 "你好" 从中间切开（每个汉字 3 字节）。
CJK_CHUNKS: list[Chunk] = [
    Chunk(seq=1, t_us=100_000, data=b"data: " + "你".encode()[:2]),
    Chunk(seq=2, t_us=200_000, data="你".encode()[2:] + b"\n\n"),
]

# CRLF 在 \r 与 \n 之间切块，不应产生额外空事件。
CRLF_CHUNKS: list[Chunk] = [
    Chunk(seq=1, t_us=10_000, data=b"data: A\r"),
    Chunk(seq=2, t_us=20_000, data=b"\n\r\ndata: B\r\n\r\n"),
]

# CRLF 切在 \r\n 之后、空行之前，也不应产生额外空事件。
CRLF_SPLIT_CHUNKS: list[Chunk] = [
    Chunk(seq=1, t_us=10_000, data=b"data: A\r\n\r"),
    Chunk(seq=2, t_us=20_000, data=b"\ndata: B\r\n\r\n"),
]

# 多事件同块：同一块里出现两个完整事件，时间偏移相同。
MULTI_EVENT_CHUNKS: list[Chunk] = [
    Chunk(seq=1, t_us=180_000, data=b"data: A\n\ndata: B\n\n"),
]

# 多行 data、空 data、注释心跳。
MIXED_CHUNKS: list[Chunk] = [
    Chunk(seq=1, t_us=1_000, data=b": keep-alive\n\ndata: line1\ndata: line2\n\n"),
    Chunk(seq=2, t_us=2_000, data=b"data:\n\ndata\n\n"),
]

# 交错工具调用：事件 1、3 为上海天气参数，2、4 为东京时区参数。
TOOL_CALL_EVENTS: list[dict] = [
    _tool_delta(1, 0, "call_sh", "get_weather", '{"city":"Shang'),
    _tool_delta(1, 1, "call_ty", "get_timezone", '{"city":"Tokyo",'),
    _tool_delta(1, 0, None, None, 'hai"}'),
    _tool_delta(1, 1, None, None, '"tz":"Asia/Tokyo"}'),
]

TOOL_CALL_CHUNKS: list[Chunk] = [
    Chunk(seq=i + 1, t_us=(i + 1) * 100_000, data=_sse(ev))
    for i, ev in enumerate(TOOL_CALL_EVENTS)
]

# 长度截断后仍收到 [DONE]：传输已结束，正文被截断。
TRUNCATED_CHUNKS: list[Chunk] = [
    Chunk(
        seq=1,
        t_us=100_000,
        data=_sse({"choices": [{"index": 0, "delta": {"content": "前半"}}]}),
    ),
    Chunk(
        seq=2,
        t_us=200_000,
        data=_sse({"choices": [{"index": 0, "delta": {}, "finish_reason": "length"}]}),
    ),
    Chunk(seq=3, t_us=300_000, data=b"data: [DONE]\n\n"),
]

# 普通 SSE 正常关闭：不要求 [DONE]，也不报缺标记。
PLAIN_SSE_CHUNKS: list[Chunk] = [
    Chunk(seq=1, t_us=100_000, data=b"data: A\n\n"),
    Chunk(seq=2, t_us=200_000, data=b"data: B\n\n"),
]


# 半段断流：只收到前三条，第二组工具参数尚未收齐。
TOOL_CALL_PARTIAL_CHUNKS: list[Chunk] = TOOL_CALL_CHUNKS[:3]
