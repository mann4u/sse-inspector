"""Textual 应用骨架：视图切换、事件表、详情与播放控制。

界面只展示与操作既有数据：录制、解析与回放共用同一套核心。
"""

from __future__ import annotations

from dataclasses import dataclass

from textual.app import App, ComposeResult
from textual.containers import Vertical, VerticalScroll
from textual.css.query import NoMatches
from textual.widgets import DataTable, Footer, Header, Static

from ..parsing import SSEEvent
from ..protocols.chat import ChatAssembler
from ..replay import PlaybackController, ReplayResult
from ..replay.clock import ScheduledEvent
from .detail_panel import detail_view_for_index
from .event_table import build_rows, move_selection
from .layout import DEFAULT_PAGE_SIZE, PageWindow, WindowLayout
from .playback import PlaybackPanel

APP_TITLE = "SSE Inspector"

VIEW_EVENTS = "events"
VIEW_DETAIL = "detail"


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
    event_gap_us: int | None = None
    status_message: str = ""
    playback_running: bool = False
    page_size: int = DEFAULT_PAGE_SIZE
    page_start: int = 0
    row_count: int = 0
    layout: WindowLayout | None = None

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
        ("d", "open_detail", "Detail"),
    )

    def __init__(self, replay: ReplayResult | None = None) -> None:
        super().__init__()
        self.state = AppState(replay=replay)
        self.controller: PlaybackController | None = None
        self.playback: PlaybackPanel | None = None
        self._mounted = False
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
        self.playback = PlaybackPanel(self.controller)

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
        self._mounted = True
        self.title = APP_TITLE
        self._setup_table()
        self._apply_layout()
        self._refresh_all()
        # Textual 定时器只唤醒界面：到期事件由 advance_due_events 按序处理。
        self.set_interval(0.05, self._tick)

    def _setup_table(self) -> None:
        table = self.query_one("#event-table", DataTable)
        table.cursor_type = "row"
        if not table.columns:
            table.add_columns("Time", "Event", "Data")
        self._fill_table()

    def _fill_table(self) -> None:
        """只渲染当前页的事件，长记录不把全部行放进表格。"""
        try:
            table = self.query_one("#event-table", DataTable)
        except NoMatches:
            return
        table.clear()
        events = self.state.events
        if not events:
            self.state.page_start = 0
            self.state.row_count = 0
            return
        self.state.selected_index = min(self.state.selected_index, len(events) - 1)
        window = PageWindow(total=len(events), page_size=self.state.page_size)
        window.page = window.page_for_index(self.state.selected_index)
        self.state.page_start = window.start
        page_events = events[window.start : window.end]
        self.state.row_count = len(page_events)
        for row in build_rows(page_events):
            table.add_row(f"{row.time_ms} ms", row.event, row.data_preview)
        cursor = self.state.selected_index - window.start
        table.move_cursor(row=cursor)

    def _refresh_all(self) -> None:
        self._fill_table()
        self._refresh_status()
        self._refresh_detail()

    def _refresh_status(self) -> None:
        try:
            status = self.query_one("#status", Static)
        except NoMatches:
            return
        s = self.state
        play = f"{s.speed:.1f}x" if s.playback_running else "Paused"
        line = f"{APP_TITLE}   {s.source_label}  {play}        mode: {s.mode_label}"
        if s.status_message:
            line += f"   {s.status_message}"
        status.update(line)

    def _refresh_detail(self) -> None:
        try:
            detail = self.query_one("#detail", Static)
        except NoMatches:
            return
        events = self.state.events
        if not events:
            detail.update("（没有事件）")
            return
        index = min(self.state.selected_index, len(events) - 1)
        replay = self.state.replay
        chat = None
        if replay is not None and replay.chat is not None:
            # 只汇总到当前选中事件为止，单步时后续事件内容不能提前出现。
            chat = ChatAssembler()
            for event in events[: index + 1]:
                chat.feed_event(event)
        view = detail_view_for_index(
            events,
            index,
            chat=chat,
            residual=replay.residual if replay is not None else None,
        )
        detail.update(view.text() if view is not None else "（没有事件）")

    def on_unmount(self) -> None:
        self._mounted = False

    def on_resize(self) -> None:
        if not self._mounted:
            return
        self._apply_layout()

    def _apply_layout(self) -> None:
        """窄窗口单独打开详情；宽窗口下方内联显示详情。"""
        layout = WindowLayout(width=self.size.width, height=self.size.height)
        self.state.layout = layout
        show_detail = layout.show_detail_inline or self.state.view == VIEW_DETAIL
        try:
            self.query_one("#detail-pane").display = show_detail
            self.query_one("#table-pane").display = (
                layout.show_detail_inline or self.state.view != VIEW_DETAIL
            )
        except NoMatches:
            return

    def _tick(self) -> None:
        if not self._mounted:
            return
        if not self.state.playback_running or self.playback is None:
            return
        self.advance_due_events()
        if self.playback.view.finished:
            self.state.playback_running = False
            self.state.paused = True
            self.state.status_message = "回放结束"
            self._refresh_status()

    # ---------------------------------------------------------------- 交互

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        # 卸载期间可能仍有排队的消息到达，忽略以避免访问已移除的节点。
        if not self._mounted:
            return
        self.state.selected_index = self.state.page_start + event.cursor_row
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
        if self.playback is None:
            return
        view = self.playback.toggle_play()
        self.state.paused = view.paused
        self.state.playback_running = not view.paused
        self.state.status_message = ""
        self._refresh_status()

    def action_step(self) -> None:
        if self.playback is None:
            return
        event = self.playback.step()
        if event is None:
            return
        self.state.visible_count = max(self.state.visible_count, event.index + 1)
        self.state.selected_index = event.index
        self._refresh_all()

    def action_speed_up(self) -> None:
        if self.playback is None:
            return
        self.state.speed = self.playback.speed_up()
        self._refresh_status()

    def action_speed_down(self) -> None:
        if self.playback is None:
            return
        self.state.speed = self.playback.speed_down()
        self._refresh_status()

    def action_open_detail(self) -> None:
        self.state.view = VIEW_DETAIL
        self._apply_layout()
        self._refresh_detail()

    async def action_back(self) -> None:
        if self.state.view != VIEW_EVENTS:
            self.state.view = VIEW_EVENTS
            self._apply_layout()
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
        due = self.playback.due(now_us) if self.playback is not None else []
        if due:
            self.state.visible_count = max(self.state.visible_count, due[-1].index + 1)
            self._refresh_all()
        return len(due)
