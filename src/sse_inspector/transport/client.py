"""HTTPX 客户端：模型 POST 流式请求与通用 GET 订阅。

认证信息只从环境变量读取，不进入请求草稿与录制文件。
用户停止会取消网络等待，已收到的块仍会排空并写入结束记录。
"""

from __future__ import annotations

import asyncio
import contextlib
import os
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any

from ..parsing import Chunk
from ..requests import RequestDraft
from .errors import (
    COMPLETED,
    CONNECTION_ERROR,
    READ_SILENCE,
    USER_STOP,
    TransportError,
    TransportFailure,
    classify_content_type,
    classify_http_status,
)
from .stream import ChunkStream, StreamTiming

try:
    import httpx
except ImportError:  # pragma: no cover - 依赖缺失时仍可做离线测试
    httpx = None  # type: ignore[assignment]

DEFAULT_READ_TIMEOUT = 30.0


@dataclass
class TransportResult:
    """一次线上接收的结果：块、结束原因与到达时间。"""

    chunks: list[Chunk] = field(default_factory=list)
    reason: str = COMPLETED
    failure: TransportFailure | None = None
    timing: StreamTiming = field(default_factory=StreamTiming)
    status_code: int | None = None

    @property
    def stopped_by_user(self) -> bool:
        return self.reason == USER_STOP


def auth_headers_from_env() -> dict[str, str]:
    """从环境变量读取认证信息；不写入录制文件或日志。"""
    token = os.environ.get("SSE_INSPECTOR_API_KEY")
    if not token:
        return {}
    return {"Authorization": f"Bearer {token}"}


def _build_request(
    url: str, draft: RequestDraft | None, mode: str, headers: dict[str, str]
) -> tuple[str, str, dict | None, dict[str, str]]:
    if mode == "sse":
        return "GET", url, None, headers
    if draft is None:
        raise TransportError(TransportFailure(CONNECTION_ERROR, "模型请求缺少请求草稿"))
    return "POST", url, draft.body(), headers


async def stream_request(
    url: str,
    draft: RequestDraft | None = None,
    mode: str = "chat",
    headers: dict[str, str] | None = None,
    read_timeout: float = DEFAULT_READ_TIMEOUT,
    clock_ns: Callable[[], int] | None = None,
    max_queue: int = 128,
    http_client: Any = None,
    on_status: Callable[[int], None] | None = None,
    on_chunk: Callable[[Chunk], None] | None = None,
) -> TransportResult:
    """发起一次流式请求并收集块。异常统一转成分类结果。

    on_status 在收到响应状态码后调用，on_chunk 在每块到达时调用（用于边录边写）。
    """
    method, url, body, req_headers = _build_request(
        url, draft, mode, dict(headers or {})
    )
    result = TransportResult()
    if httpx is None:
        result.reason = CONNECTION_ERROR
        result.failure = TransportFailure(CONNECTION_ERROR, "未安装 httpx")
        return result

    client_kwargs: dict = {"timeout": httpx.Timeout(read_timeout)}
    client: Any = http_client or httpx.AsyncClient(**client_kwargs)
    own_client = http_client is None
    try:
        async with client.stream(
            method, url, json=body, headers=req_headers
        ) as response:
            result.status_code = response.status_code
            if on_status is not None:
                on_status(response.status_code)
            http_kind = classify_http_status(response.status_code)
            if http_kind is not None:
                result.reason = http_kind
                result.failure = TransportFailure(
                    http_kind, f"HTTP {response.status_code}"
                )
                return result
            content_kind = classify_content_type(
                response.headers.get("content-type"), mode
            )
            if content_kind is not None:
                result.reason = content_kind
                result.failure = TransportFailure(content_kind)
                return result

            stream = ChunkStream(
                _ResponseBytes(response),
                clock_ns=clock_ns,
                max_queue=max_queue,
            )
            async for chunk in stream.chunks():
                result.chunks.append(chunk)
                if on_chunk is not None:
                    on_chunk(chunk)
            result.timing = stream.timing
            result.reason = COMPLETED
            return result
    except (httpx.TimeoutException, asyncio.TimeoutError):
        result.reason = READ_SILENCE
        result.failure = TransportFailure(READ_SILENCE)
        return result
    except (httpx.HTTPError, OSError):
        result.reason = CONNECTION_ERROR
        result.failure = TransportFailure(CONNECTION_ERROR)
        return result
    finally:
        if own_client:
            await client.aclose()


class _ResponseBytes:
    """把 HTTPX 响应的 aiter_bytes 适配成 ByteSource。"""

    def __init__(self, response: object) -> None:
        self._response = response

    async def aiter_bytes(self) -> AsyncIterator[bytes]:
        iterator = self._response.aiter_bytes()  # type: ignore[attr-defined]
        async for data in iterator:
            yield data


async def stream_with_stop(
    url: str,
    draft: RequestDraft | None = None,
    mode: str = "chat",
    stop_event: asyncio.Event | None = None,
    **kwargs: Any,
) -> TransportResult:
    """带停止信号的流式请求：停止后不再等待新块，排空已收数据。"""
    task = asyncio.create_task(stream_request(url, draft, mode, **kwargs))
    if stop_event is None:
        return await task
    stop_wait = asyncio.create_task(stop_event.wait())
    done, pending = await asyncio.wait(
        {task, stop_wait}, return_when=asyncio.FIRST_COMPLETED
    )
    for p in pending:
        if p is stop_wait:
            p.cancel()
    if stop_wait in done and task not in done:
        # 用户停止：取消网络等待，等待已收数据落盘。
        task.cancel()
        partial = TransportResult()
        with contextlib.suppress(asyncio.CancelledError):
            partial = await task
        partial.reason = USER_STOP
        partial.failure = None
        return partial
    return task.result()


async def wait_with_stop(
    coro: Any,
    stop_event: asyncio.Event | None = None,
) -> TransportResult:
    """包装一个等待中的协程，使停止能退出等待且不产生假正文。"""
    if stop_event is None:
        return await coro
    task = asyncio.ensure_future(coro)
    stop_wait = asyncio.create_task(stop_event.wait())
    done, _ = await asyncio.wait({task, stop_wait}, return_when=asyncio.FIRST_COMPLETED)
    if stop_wait in done and task not in done:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        return TransportResult(reason=USER_STOP, failure=None)
    stop_wait.cancel()
    return task.result()
