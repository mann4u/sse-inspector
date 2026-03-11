"""事件表：按时间排列事件，只显示已揭示的部分。"""

from __future__ import annotations

from dataclasses import dataclass

from ..parsing import SSEEvent


@dataclass(frozen=True)
class EventRow:
    index: int
    time_ms: int
    event: str
    data_preview: str


def format_time_ms(t_us: int) -> str:
    return f"{t_us // 1000} ms"


def shorten(text: str, limit: int = 40) -> str:
    single = text.replace("\n", "\\n")
    if len(single) <= limit:
        return single
    return single[: limit - 1] + "…"


def build_rows(events: list[SSEEvent]) -> list[EventRow]:
    """把事件转成表格行：时间为相对毫秒，数据超长截断。"""
    return [
        EventRow(
            index=e.index,
            time_ms=e.source.t_us // 1000,
            event=e.event,
            data_preview=shorten(e.data),
        )
        for e in events
    ]


def move_selection(current: int, delta: int, total: int) -> int:
    """方向键只移动选中行，不改变可见事件数。"""
    if total <= 0:
        return 0
    return max(0, min(total - 1, current + delta))


def selection_detail_line(event: SSEEvent, chunk_range: str, gap_us: int | None) -> str:
    """详情顶部：来源块范围与事件间隔。"""
    line = f"Source: chunks {chunk_range}"
    if gap_us is not None:
        line += f"     Event gap: {gap_us // 1000} ms"
    return line
