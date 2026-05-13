"""诊断层：时间统计、结束原因与敏感信息隔离检查。"""

from .redaction import (
    contains_secret,
    redact_text,
)
from .timing import (
    TimingReport,
    compute_timing,
)

__all__ = [
    "TimingReport",
    "compute_timing",
    "contains_secret",
    "redact_text",
]
