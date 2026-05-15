"""线上录制：把一次流式请求的响应体逐块写入 JSONL 录制文件。

复用现有请求构造、传输层与录制会话，不另建事件拆分逻辑。
认证信息只从环境变量读取；通用 GET 不携带模型凭据。
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .parsing import Chunk
from .recording.format import REASON_COMPLETED, REASON_ERROR, REASON_USER_STOP
from .recording.session import RecordingSession
from .recording.writer import RecordingWriter
from .requests import RequestDraft
from .transport import COMPLETED, USER_STOP, TransportResult, stream_request


@dataclass
class RecordOutcome:
    """一次线上录制的结果。"""

    path: Path
    result: TransportResult
    session: RecordingSession
    end_reason: str


def _end_reason(result: TransportResult) -> str:
    if result.reason == COMPLETED:
        return REASON_COMPLETED
    if result.reason == USER_STOP:
        return REASON_USER_STOP
    return REASON_ERROR


async def record_request(
    url: str,
    out_path: str | Path,
    mode: str = "chat",
    draft: RequestDraft | None = None,
    headers: dict[str, str] | None = None,
    read_timeout: float = 30.0,
    http_client: Any = None,
) -> RecordOutcome:
    """发起一次流式请求并边收边写入录制文件。"""
    path = Path(out_path)
    writer = RecordingWriter(path)
    session = RecordingSession(writer=writer, mode=mode)
    last_t_us = 0

    def on_status(status_code: int) -> None:
        session.http = status_code
        session.start()

    def on_chunk(chunk: Chunk) -> None:
        nonlocal last_t_us
        last_t_us = chunk.t_us
        session.ingest(chunk)

    try:
        result = await stream_request(
            url,
            draft=draft,
            mode=mode,
            headers=dict(headers or {}),
            read_timeout=read_timeout,
            http_client=http_client,
            on_status=on_status,
            on_chunk=on_chunk,
        )
    except asyncio.CancelledError:
        # 取消时排空已写入的块并补上结束记录，不丢已收数据。
        if not session.started:
            session.start()
        session.stop(REASON_USER_STOP, last_t_us)
        raise

    if not session.started:
        session.start()
    reason = _end_reason(result)
    session.stop(reason, last_t_us)
    return RecordOutcome(path=path, result=result, session=session, end_reason=reason)


def run_record(
    url: str,
    out_path: str | Path,
    mode: str = "chat",
    draft: RequestDraft | None = None,
    headers: dict[str, str] | None = None,
    read_timeout: float = 30.0,
    http_client: Any = None,
) -> RecordOutcome:
    """同步入口：供命令行调用；Ctrl+C 时通过取消写入停止记录。"""
    return asyncio.run(
        record_request(
            url,
            out_path,
            mode=mode,
            draft=draft,
            headers=headers,
            read_timeout=read_timeout,
            http_client=http_client,
        )
    )
