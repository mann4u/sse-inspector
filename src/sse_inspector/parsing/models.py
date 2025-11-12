"""解析层公共数据模型。

块（Chunk）是唯一输入：网络层、文件层与回放层都把字节块交给同一套解析器。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Chunk:
    """一次读到的响应体字节块，带从 1 开始的序号与相对微秒时间。"""

    seq: int
    t_us: int
    data: bytes


@dataclass(frozen=True)
class SourceRange:
    """事件在原始字节流中的来源范围（半开区间 [start_offset, end_offset)）。"""

    start_offset: int
    end_offset: int
    seq_start: int
    seq_end: int
    t_us: int

    @property
    def byte_length(self) -> int:
        return self.end_offset - self.start_offset


@dataclass(frozen=True)
class SSEEvent:
    """一条完整分发的通用 SSE 事件。"""

    index: int
    event: str
    data: str
    id: object  # Optional[str]，保留 None 表示从未出现过 id 字段
    source: SourceRange


@dataclass(frozen=True)
class Comment:
    """注释行（通常为心跳），进入原始视图但不增加数据事件数。"""

    text: str
    raw: str
    offset: int
    seq: int
    t_us: int


@dataclass(frozen=True)
class Residual:
    """流结束时尚未被分隔空行分发的残片，仅供排查，不计作完整事件。"""

    fields: tuple[str, ...]
    partial_line: str
    start_offset: int
    end_offset: int
    seq_start: int
    seq_end: int

    @property
    def text(self) -> str:
        parts = list(self.fields)
        if self.partial_line:
            parts.append(self.partial_line)
        return "\n".join(parts)
