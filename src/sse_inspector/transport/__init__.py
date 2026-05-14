"""传输层：HTTPX 异步流、超时、读取与停止。"""

from .client import (
    TransportResult,
    auth_headers_from_env,
    stream_request,
    wait_with_stop,
)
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
    "StreamTiming",
    "TransportError",
    "TransportFailure",
    "TransportResult",
    "auth_headers_from_env",
    "classify_content_type",
    "classify_http_status",
    "stream_request",
    "wait_with_stop",
]
