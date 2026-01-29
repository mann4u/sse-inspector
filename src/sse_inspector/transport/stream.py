"""HTTPX 异步流接收：把解压后的响应体字节块交给记录队列。

模型接口采用 POST，通用订阅采用 GET。块边界是客户端实际读取的块，
不能据此推断网络分包。到达时立即记录序号与相对时间。
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Protocol

from ..parsing import Chunk

# 默认读取超时（秒）
DEFAULT_READ_TIMEOUT = 30.0
# 心跳更新最近收包时间，不更新首段正文或最近正文时间


class ByteSource(Protocol):
    """可迭代的字节块来源（HTTPX 响应或测试替身）。"""

    def aiter_bytes(self) -> AsyncIterator[bytes]: ...


@dataclass
class StreamTiming:
    """到达时间统计。"""

    first_nonempty_bytes_us: int | None = None
    first_complete_event_us: int | None = None
    first_body_text_us: int | None = None
    last_chunk_us: int | None = None
    last_receive_us: int | None = None
    last_body_text_us: int | None = None

    def mark_receive(self, now_us: int) -> None:
        self.last_receive_us = now_us

    def mark_body_text(self, now_us: int) -> None:
        if self.first_body_text_us is None:
            self.first_body_text_us = now_us
        self.last_body_text_us = now_us


class ChunkStream:
    """把字节块转成带序号与相对微秒的 Chunk。

    序号从 1 开始；时间从发出请求前的单调时钟起点计算。
    用户停止通过 `stop()` 触发，取消网络等待并排空已收数据。
    """

    def __init__(
        self,
        source: ByteSource,
        clock_ns: Callable[[], int] | None = None,
        max_queue: int = 128,
    ) -> None:
        self._source = source
        self._clock_ns = clock_ns or time.monotonic_ns
        self._start_ns = self._clock_ns()
        self._seq = 0
        self._stopped = False
        self._queue: asyncio.Queue[Chunk | None] = asyncio.Queue(maxsize=max_queue)
        self._backlog_warned = False
        self.timing = StreamTiming()
        self._reader_task: asyncio.Task[None] | None = None

    def stop(self) -> None:
        """请求停止：取消网络等待，已收到的块仍会被排空。"""
        self._stopped = True
        task = self._reader_task
        if task is not None and not task.done():
            task.cancel()

    @property
    def stopped(self) -> bool:
        return self._stopped

    @property
    def backlog(self) -> int:
        """队列中待处理块数；写入变慢时用于显示积压。"""
        return self._queue.qsize()

    @property
    def max_queue(self) -> int:
        return self._queue.maxsize

    async def _read(self) -> None:
        try:
            async for data in self._source.aiter_bytes():
                if not data:
                    continue
                now_us = (self._clock_ns() - self._start_ns) // 1000
                self._seq += 1
                chunk = Chunk(seq=self._seq, t_us=now_us, data=data)
                if self._stopped:
                    # 停止后不再写入新块，但已入队的继续排空。
                    break
                await self._queue.put(chunk)
                self.timing.mark_receive(now_us)
                if self.timing.first_nonempty_bytes_us is None:
                    self.timing.first_nonempty_bytes_us = now_us
                self.timing.last_chunk_us = now_us
                if self._stopped:
                    break
        finally:
            with contextlib.suppress(asyncio.QueueFull):
                self._queue.put_nowait(None)

    async def chunks(self) -> AsyncIterator[Chunk]:
        """异步产出 Chunk；队列满时等待，禁止静默丢块。"""
        self._reader_task = asyncio.create_task(self._read())
        try:
            while True:
                item = await self._queue.get()
                if item is None:
                    break
                yield item
        finally:
            if self._reader_task is not None and not self._reader_task.done():
                self._reader_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await self._reader_task

    async def wait_drained(self, timeout: float | None = None) -> None:
        """等待队列排空。"""
        if self._reader_task is None:
            return
        await asyncio.wait_for(self._reader_task, timeout=timeout)
