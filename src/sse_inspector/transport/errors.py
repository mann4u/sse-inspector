"""连接故障分类：将连接失败、鉴权或限流、内容类型不符、读取静默与用户停止分开。

不把原始异常字符串写入录制文件；分类结果只保留枚举与简短说明。
"""

from __future__ import annotations

from dataclasses import dataclass

# 网络连接层面的结果
CONNECTION_ERROR = "connection_error"
HTTP_AUTH_ERROR = "http_auth_error"
HTTP_RATE_LIMITED = "http_rate_limited"
HTTP_ERROR = "http_error"
CONTENT_TYPE_MISMATCH = "content_type_mismatch"
READ_SILENCE = "read_silence"
USER_STOP = "user_stop"
COMPLETED = "completed"

# 分类 → 中文说明
DESCRIPTIONS = {
    CONNECTION_ERROR: "连接失败",
    HTTP_AUTH_ERROR: "HTTP 鉴权错误",
    HTTP_RATE_LIMITED: "HTTP 限流错误",
    HTTP_ERROR: "HTTP 错误",
    CONTENT_TYPE_MISMATCH: "内容类型不符",
    READ_SILENCE: "读取静默（超时）",
    USER_STOP: "用户主动停止",
    COMPLETED: "正常结束",
}


@dataclass(frozen=True)
class TransportFailure:
    kind: str
    detail: str = ""

    @property
    def description(self) -> str:
        return DESCRIPTIONS.get(self.kind, self.kind)


class TransportError(Exception):
    """携带分类结果的传输异常。"""

    def __init__(self, failure: TransportFailure) -> None:
        super().__init__(failure.description)
        self.failure = failure


class StopRequested(Exception):
    """用户主动停止，与模型生成失败区分。"""


def classify_http_status(status: int) -> str | None:
    """按 HTTP 状态分类；2xx 返回 None。"""
    if 200 <= status < 300:
        return None
    if status in (401, 403):
        return HTTP_AUTH_ERROR
    if status == 429:
        return HTTP_RATE_LIMITED
    return HTTP_ERROR


def classify_content_type(content_type: str | None, mode: str) -> str | None:
    """检查响应内容类型是否符合预期。"""
    if not content_type:
        return CONTENT_TYPE_MISMATCH
    lowered = content_type.lower()
    if mode == "sse":
        return None if "text/event-stream" in lowered else CONTENT_TYPE_MISMATCH
    # Chat 流式响应通常为 text/event-stream 或 application/json
    if "text/event-stream" in lowered or "application/json" in lowered:
        return None
    return CONTENT_TYPE_MISMATCH
