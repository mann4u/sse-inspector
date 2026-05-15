"""一次录制会话：接收块、写盘、喂解析器，并与界面刷新解耦。

录制在后台任务中持续进行；界面暂停跟随或刷新变慢时，
网络接收与写盘继续，不丢块、不阻塞界面线程。
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field

from ..parsing import Chunk, Comment, Residual, SSEEvent, SSEParser
from .format import FORMAT_VERSION, ChunkRecord, EndRecord, StartRecord
from .writer import RecordingWriter


@dataclass
class RecordingSession:
    """一次录制会话：接收块、写盘、喂解析器，互不阻塞。"""

    writer: RecordingWriter
    mode: str = "sse"
    http: int | None = None
    parser: SSEParser = field(default_factory=SSEParser)
    events_seen: int = 0
    chunks_written: int = 0
    errors: list[str] = field(default_factory=list)
    stopped: bool = False
    _started: bool = False

    @property
    def started(self) -> bool:
        return self._started

    def start(self) -> None:
        if not self._started:
            self.writer.start(
                StartRecord(v=FORMAT_VERSION, mode=self.mode, http=self.http)
            )
            self._started = True

    def ingest(self, chunk: Chunk) -> list[SSEEvent]:
        """写入一块并立刻解析；返回该块新产生的事件。"""
        if not self._started:
            self.start()
        self.writer.append_chunk(ChunkRecord(chunk.seq, chunk.t_us, chunk.data))
        self.chunks_written += 1
        self.parser.feed(chunk)
        new_events = self.parser.take_events()
        self.events_seen += len(new_events)
        return new_events

    def stop(self, reason: str, t_us: int) -> EndRecord:
        """停止录制：排空已收数据后写入结束记录。"""
        self.stopped = True
        end = EndRecord(t_us=t_us, reason=reason, count=self.chunks_written)
        self.writer.finish(end)
        return end

    def comments(self) -> list[Comment]:
        return self.parser.comments

    def residual(self) -> Residual:
        return self.parser.finish()


async def run_recording(
    chunks: AsyncIterator[Chunk],
    session: RecordingSession,
    on_event: Callable[[list[SSEEvent]], None] | None = None,
    stop_reason: str = "completed",
) -> RecordingSession:
    """在后台任务中消费块流并录制；界面回调只收到新增事件。"""
    session.start()
    last_t = 0
    try:
        async for chunk in chunks:
            last_t = chunk.t_us
            new_events = session.ingest(chunk)
            if on_event is not None and new_events:
                on_event(new_events)
    except asyncio.CancelledError:
        # 取消时排空已收数据并写入结束记录，不丢块。
        session.stop("user_stop", last_t)
        raise
    session.stop(stop_reason, last_t)
    return session
