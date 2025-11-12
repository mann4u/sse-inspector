"""解析层：通用 SSE 与 Chat Completions 增量解析共用同一输入模型。"""

from .models import Chunk, Comment, Residual, SourceRange, SSEEvent
from .sse import SSEParser, parse_chunks

__all__ = [
    "Chunk",
    "Comment",
    "Residual",
    "SSEEvent",
    "SSEParser",
    "SourceRange",
    "parse_chunks",
]
