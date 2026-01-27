"""时间统计：最长块间隔、正文停顿与最后一块到连接结束的时间。

心跳会更新最近收包时间，但不能更新首段正文或最近正文时间。
没有时间戳的普通 SSE 文件只显示事件顺序。
"""

from __future__ import annotations

from dataclasses import dataclass

from ..parsing import Chunk, SSEEvent


@dataclass(frozen=True)
class TimingReport:
    first_nonempty_bytes_us: int | None
    first_complete_event_us: int | None
    first_body_text_us: int | None
    last_body_text_us: int | None
    last_chunk_us: int | None
    last_receive_us: int | None
    max_chunk_gap_us: int | None
    body_stall_us: int | None
    tail_after_last_chunk_us: int | None

    def lines(self) -> list[str]:
        out = []
        if self.max_chunk_gap_us is not None:
            out.append(f"最长块间隔：{self.max_chunk_gap_us / 1000:.0f} ms")
        if self.body_stall_us is not None:
            out.append(f"正文停顿：{self.body_stall_us / 1000:.0f} ms")
        if self.tail_after_last_chunk_us is not None:
            out.append(
                f"最后一块到连接结束：{self.tail_after_last_chunk_us / 1000:.0f} ms"
            )
        return out


def compute_timing(
    chunks: list[Chunk],
    events: list[SSEEvent] | None = None,
    end_t_us: int | None = None,
    receive_times_us: list[int] | None = None,
    body_text_times_us: list[int] | None = None,
) -> TimingReport:
    """从块时间与收包/正文时间计算三类时间统计。"""
    chunk_times = [c.t_us for c in chunks]
    first_nonempty = chunk_times[0] if chunk_times else None
    last_chunk = chunk_times[-1] if chunk_times else None

    max_gap: int | None = None
    for i in range(1, len(chunk_times)):
        gap = chunk_times[i] - chunk_times[i - 1]
        if max_gap is None or gap > max_gap:
            max_gap = gap

    first_event = events[0].source.t_us if events else None
    body_times = body_text_times_us or []
    first_body = body_times[0] if body_times else None
    last_body = body_times[-1] if body_times else None

    receive = receive_times_us or chunk_times
    last_receive = receive[-1] if receive else last_chunk

    body_stall: int | None = None
    if len(body_times) >= 2:
        body_stall = max(
            body_times[i] - body_times[i - 1] for i in range(1, len(body_times))
        )

    tail: int | None = None
    if end_t_us is not None and last_chunk is not None:
        tail = max(0, end_t_us - last_chunk)

    return TimingReport(
        first_nonempty_bytes_us=first_nonempty,
        first_complete_event_us=first_event,
        first_body_text_us=first_body,
        last_body_text_us=last_body,
        last_chunk_us=last_chunk,
        last_receive_us=last_receive,
        max_chunk_gap_us=max_gap,
        body_stall_us=body_stall,
        tail_after_last_chunk_us=tail,
    )


def heartbeat_updates_last_receive_only(
    last_receive_us: int,
    first_body_text_us: int | None,
    last_body_text_us: int | None,
    heartbeat_t_us: int,
) -> tuple[int, int | None, int | None]:
    """心跳只更新最近收包时间，不更新首段正文或最近正文时间。"""
    return heartbeat_t_us, first_body_text_us, last_body_text_us
