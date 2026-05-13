"""离线回放：把录制文件还原为与在线相同的输入对象并复用同一解析器。

回放模块不持有网络客户端或密钥，打开文件不会发起请求。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ..diagnostics.timing import TimingReport, compute_timing
from ..parsing import Chunk, Comment, Residual, SSEEvent, SSEParser
from ..protocols.chat import ChatAssembler
from ..recording.format import ChunkRecord
from ..recording.reader import RecordingLoad, load_recording
from .clock import ScheduledEvent


@dataclass
class ReplayResult:
    """一次离线回放的完整结果。"""

    load: RecordingLoad
    chunks: list[Chunk] = field(default_factory=list)
    events: list[SSEEvent] = field(default_factory=list)
    comments: list[Comment] = field(default_factory=list)
    residual: Residual | None = None
    chat: ChatAssembler | None = None
    schedule: list[ScheduledEvent] = field(default_factory=list)
    timing: TimingReport | None = None

    @property
    def event_count(self) -> int:
        return len(self.events)

    @property
    def gap_us(self) -> int | None:
        """事件间隔（毫秒级定位用）：仅当恰有两个事件时给出。"""
        if len(self.events) != 2:
            return None
        return self.events[1].source.t_us - self.events[0].source.t_us


def chunks_from_records(records: list[ChunkRecord]) -> list[Chunk]:
    return [Chunk(seq=r.seq, t_us=r.t_us, data=r.data) for r in records]


def replay_chunks(chunks: list[Chunk], mode: str = "chat") -> ReplayResult:
    """用与在线相同的 SSEParser 解析一组字节块。"""
    parser = SSEParser()
    for chunk in chunks:
        parser.feed(chunk)
    residual = parser.finish()
    events = parser.events
    comments = parser.comments
    chat: ChatAssembler | None = None
    if mode == "chat":
        chat = ChatAssembler()
        for event in events:
            chat.feed_event(event)
    schedule = [ScheduledEvent(index=e.index, t_us=e.source.t_us) for e in events]
    return ReplayResult(
        load=RecordingLoad(status="replayed"),
        chunks=chunks,
        events=events,
        comments=comments,
        residual=residual,
        chat=chat,
        schedule=schedule,
    )


def replay_file(path: str | Path) -> ReplayResult:
    """读取录制文件并离线回放；不发起任何网络请求。"""
    load = load_recording(path)
    chunks = chunks_from_records(load.chunks)
    result = replay_chunks(chunks, mode=load.start.mode if load.start else "sse")
    result.load = load
    result.timing = replay_timing(chunks, result.events, load.end)
    return result


def replay_timing(
    chunks: list[Chunk],
    events: list[SSEEvent],
    end: object | None,
) -> TimingReport:
    """从块、事件与结束记录计算三类时间统计。"""
    body_times = [e.source.t_us for e in events if e.data]
    end_t = getattr(end, "t_us", None)
    return compute_timing(
        chunks,
        events,
        end_t_us=end_t,
        body_text_times_us=body_times or None,
    )


def compare_online_offline(
    chunks: list[Chunk], load: RecordingLoad, mode: str | None = None
) -> list[str]:
    """比较在线直接解析与写入文件读回后的结果，返回差异列表（空表示一致）。"""
    if mode is None:
        mode = load.start.mode if load.start else "sse"
    online = replay_chunks(chunks, mode=mode)
    offline = replay_chunks(chunks_from_records(load.chunks), mode=mode)
    diffs: list[str] = []
    if len(online.events) != len(offline.events):
        diffs.append(
            f"事件数不同：在线 {len(online.events)}，离线 {len(offline.events)}"
        )
        return diffs
    # 长度已在上方单独比较；按索引逐条核对，避免依赖 zip(strict=)。
    for i in range(len(online.events)):
        a = online.events[i]
        b = offline.events[i]
        if (
            a.index != b.index
            or a.data != b.data
            or a.event != b.event
            or a.id != b.id
            or a.source != b.source
        ):
            diffs.append(f"事件 {a.index} 不一致：在线 {a}，离线 {b}")
    if online.residual != offline.residual:
        diffs.append("末尾残片不一致")
    return diffs

