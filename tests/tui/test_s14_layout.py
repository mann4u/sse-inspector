"""S14 验收：窄窗口、中文长行、滚动到旧事件。"""

from __future__ import annotations

import asyncio

from sse_inspector.parsing import Chunk
from sse_inspector.replay import replay_chunks
from sse_inspector.ui import SSEInspectorApp
from sse_inspector.ui.event_table import shorten
from sse_inspector.ui.layout import NARROW_WIDTH, WindowLayout, scroll_detail_position


def _run(coro):
    return asyncio.run(coro)


def test_s14_narrow_window_has_separate_detail():
    layout = WindowLayout(width=NARROW_WIDTH - 10, height=20)
    assert layout.narrow is True
    assert layout.show_detail_inline is False


def test_s14_chinese_long_line_is_readable_in_detail():
    long_text = "中文长行" * 50
    chunks = [Chunk(1, 1_000, ("data: " + long_text + "\n\n").encode())]
    replay = replay_chunks(chunks)

    async def scenario():
        app = SSEInspectorApp(replay=replay)
        async with app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await pilot.press("n")
            detail = str(app.query_one("#detail").render())
            assert long_text in detail
            assert shorten(long_text).endswith("…")
        return True

    assert _run(scenario()) is True


def test_s14_scroll_to_old_event_keeps_selection_and_focus():
    assert scroll_detail_position(selected=2, current_offset=80, total=100) == 2


def test_s14_esc_returns_from_detail_without_losing_position():
    chunks = [Chunk(1, 1_000, b"data: A\n\n"), Chunk(2, 2_000, b"data: B\n\n")]
    replay = replay_chunks(chunks)

    async def scenario():
        app = SSEInspectorApp(replay=replay)
        async with app.run_test(size=(40, 20)) as pilot:
            await pilot.pause()
            await pilot.press("n")
            await pilot.press("n")
            await pilot.press("up")
            selected = app.state.selected_index
            app.state.view = "detail"
            await pilot.press("escape")
            assert app.state.view == "events"
            assert app.state.selected_index == selected
        return True

    assert _run(scenario()) is True
