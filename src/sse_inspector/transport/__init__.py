"""传输层：HTTPX 异步流、超时、读取与停止。"""

from .errors import (
    COMPLETED,
    CONNECTION_ERROR,
    CONTENT_TYPE_MISMATCH,
    DESCRIPTIONS,
    HTTP_AUTH_ERROR,
    HTTP_ERROR,
    HTTP_RATE_LIMITED,
    READ_SILENCE,
    USER_STOP,
    StopRequested,
    TransportError,
    TransportFailure,
    classify_content_type,
    classify_http_status,
)
from .stream import ByteSource, ChunkStream, StreamTiming

__all__ = [
    "COMPLETED",
    "CONNECTION_ERROR",
    "CONTENT_TYPE_MISMATCH",
    "DESCRIPTIONS",
    "HTTP_AUTH_ERROR",
    "HTTP_ERROR",
    "HTTP_RATE_LIMITED",
    "READ_SILENCE",
    "USER_STOP",
    "ByteSource",
    "ChunkStream",
    "StopRequested",
    "StreamTiming",
    "TransportError",
    "TransportFailure",
    "classify_content_type",
    "classify_http_status",
]
