"""诊断层：时间统计、结束原因与敏感信息隔离检查。"""

from .redaction import (
    SYNTHETIC_MARKER,
    contains_secret,
    find_synthetic_marker,
    redact_text,
)
from .timing import (
    TimingReport,
    compute_timing,
    heartbeat_updates_last_receive_only,
)

__all__ = [
    "SYNTHETIC_MARKER",
    "TimingReport",
    "compute_timing",
    "contains_secret",
    "find_synthetic_marker",
    "heartbeat_updates_last_receive_only",
    "redact_text",
]
