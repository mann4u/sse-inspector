"""Textual 应用骨架：视图切换、事件表、详情与播放控制。

界面只展示与操作既有数据：录制、解析与回放共用同一套核心。
"""

from __future__ import annotations

from dataclasses import dataclass

from textual.app import App, ComposeResult
from textual.containers import Vertical, VerticalScroll
from textual.widgets import DataTable, Footer, Header, Static

from ..parsing import SSEEvent
from ..replay import PlaybackController, ReplayResult
from ..replay.clock import ScheduledEvent
from .event_table import build_rows, format_time_ms, move_selection, shorten

APP_TITLE = "SSE Inspector"

VIEW_EVENTS = "events"
VIEW_DETAIL = "detail"
VIEW_RAW = "raw"
VIEW_ASSEMBLY = "assembly"


@dataclass
class AppState:
    """应用状态：回放结果、可见事件与当前选择。"""

    replay: ReplayResult | None = None
    visible_count: int = 0
    selected_index: int = 0
    view: str = VIEW_EVENTS
    speed: float = 1.0
    paused: bool = True
    source_label: str = "Replay"
    mode_label: str = "SSE"
    selected_chunk_range: str = ""
    event_gap_us: int | None = None
    status_message: str = ""
    follow_paused: bool = False
    playback_running: bool = False

    @property
    def events(self) -> list[SSEEvent]:
        if self.replay is None:
            return []
        return self.replay.events[: self.visible_count]


class SSEInspectorApp(App[None]):
    """SSE Inspector 终端界面。"""

    CSS = """
    Screen { layout: vertical; }
    #table-pane { height: 1fr; }
    #detail-pane { height: 1fr; }
    #status { height: auto; }
    #footer { height: auto; }
    """

    BINDINGS = (  # type: ignore[misc]
        ("space", "toggle_play", "Play/Pause"),
        ("n", "step", "Step"),
        ("plus", "speed_up", "Speed+"),
        ("minus", "speed_down", "Speed-"),
        ("q", "quit", "Back"),
        ("escape", "back", "Back"),
        ("down", "cursor_down", "Down"),
        ("up", "cursor_up", "Up"),
    )

    def __init__(self, replay: ReplayResult | None = None) -> None:
        super().__init__()
        self.state = AppState(replay=replay)
        self.controller: PlaybackController | None = None
        if replay is not None:
            self._init_replay(replay)

    def _init_replay(self, replay: ReplayResult) -> None:
        self.state.replay = replay
        self.state.visible_count = 0
        self.state.event_gap_us = replay.gap_us
        self.state.mode_label = (
            "Chat" if replay.load.start and replay.load.start.mode == "chat" else "SSE"
        )
        events = [
            ScheduledEvent(index=e.index, t_us=e.source.t_us) for e in replay.events
        ]
        self.controller = PlaybackController(events=events)
        self.controller.revealed = 0

    # ---------------------------------------------------------------- 布局

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        yield Static("", id="status")
        with Vertical(id="table-pane"):
            yield DataTable(id="event-table")
        with Vertical(id="detail-pane"), VerticalScroll(id="detail-scroll"):
            yield Static("", id="detail")
        yield Footer()

    def on_mount(self) -> None:
        self.title = APP_TITLE
        self._setup_table()
        self._refresh_all()

    def _setup_table(self) -> None:
        table = self.query_one("#event-table", DataTable)
        table.cursor_type = "row"
        if not table.columns:
            table.add_columns("Time", "Event", "Data")
        self._fill_table()

    def _fill_table(self) -> None:
        table = self.query_one("#event-table", DataTable)
        table.clear()
        for row in build_rows(self.state.events):
            table.add_row(
                format_time_ms(row.time_ms * 1000), row.event, row.data_preview
            )
        if self.state.events:
            idx = min(self.state.selected_index, len(self.state.events) - 1)
            table.move_cursor(row=idx)
            self.state.selected_index = idx

    def _refresh_all(self) -> None:
        self._fill_table()
        self._refresh_status()
        self._refresh_detail()

    def _refresh_status(self) -> None:
        s = self.state
        play = f"{s.speed:.1f}x" if s.playback_running else "Paused"
        line = f"{APP_TITLE}   {s.source_label}  {play}        mode: {s.mode_label}"
        if s.status_message:
            line += f"   {s.status_message}"
        self.query_one("#status", Static).update(line)

    def _refresh_detail(self) -> None:
        detail = self.query_one("#detail", Static)
        events = self.state.events
        if not events:
            detail.update("（没有事件）")
            return
        event = events[min(self.state.selected_index, len(events) - 1)]
        lines = [
            f"Source: chunks {event.source.seq_start}-{event.source.seq_end}"
            + (
                f"     Event gap: {self.state.event_gap_us // 1000} ms"
                if self.state.event_gap_us is not None
                else ""
            ),
            f"Time: {_format_time(event.source.t_us)}    Event: {event.event}",
            "Raw:",
            event.data,
        ]
        if self.state.replay and self.state.replay.chat is not None:
            chat = self.state.replay.chat
            for part in chat.ordered_tool_calls():
                lines.append(
                    f"Tool[{part.choice_index}.{part.tool_index}] "
                    f"{part.name or '?'} {part.arguments} ({part.arguments_state()})"
                )
            for part in chat.contents.values():
                lines.append(f"Content[{part.choice_index}]: {part.text}")
        detail.update("\n".join(lines))

    # ---------------------------------------------------------------- 交互

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        self.state.selected_index = event.cursor_row
        self._refresh_detail()

    def action_cursor_down(self) -> None:
        self.state.selected_index = move_selection(
            self.state.selected_index, 1, len(self.state.events)
        )
        self._refresh_detail()

    def action_cursor_up(self) -> None:
        self.state.selected_index = move_selection(
            self.state.selected_index, -1, len(self.state.events)
        )
        self._refresh_detail()

    def action_toggle_play(self) -> None:
        if self.controller is None:
            return
        self.state.paused = not self.state.paused
        self.state.playback_running = not self.state.paused
        if self.state.paused:
            self.controller.pause()
        else:
            self.controller.resume()
        self._refresh_status()

    def action_step(self) -> None:
        if self.controller is None:
            return
        event = self.controller.step()
        if event is None:
            return
        self.state.visible_count = max(self.state.visible_count, event.index + 1)
        self.state.selected_index = event.index
        self._refresh_all()

    def action_speed_up(self) -> None:
        if self.controller is None:
            return
        speed = min(16.0, self.state.speed * 2.0)
        self.state.speed = speed
        self.controller.set_speed(speed)
        self._refresh_status()

    def action_speed_down(self) -> None:
        if self.controller is None:
            return
        speed = max(0.25, self.state.speed / 2.0)
        self.state.speed = speed
        self.controller.set_speed(speed)
        self._refresh_status()

    async def action_back(self) -> None:
        if self.state.view != VIEW_EVENTS:
            self.state.view = VIEW_EVENTS
            self._refresh_detail()
        else:
            self.exit()  # type: ignore[override]

    # ---------------------------------------------------------------- 对外

    def load_replay(self, replay: ReplayResult) -> None:
        self._init_replay(replay)
        self._refresh_all()

    def visible_events(self) -> list[SSEEvent]:
        return self.state.events

    def set_visible_count(self, count: int) -> None:
        self.state.visible_count = count
        self._refresh_all()

    def advance_due_events(self, now_us: int | None = None) -> int:
        """按虚拟时间揭示到期事件；返回本次新增数量。"""
        if self.controller is None:
            return 0
        due = self.controller.due_events(now_us)
        if due:
            self.state.visible_count = max(self.state.visible_count, due[-1].index + 1)
            self._refresh_all()
        return len(due)


def _format_time(t_us: int) -> str:
    return format_time_ms(t_us)


def _shorten(text: str, limit: int = 40) -> str:
    return shorten(text, limit)
