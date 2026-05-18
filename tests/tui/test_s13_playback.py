"""S13 验收：两倍速、暂停、单步，同一块含多事件。"""

from __future__ import annotations

import asyncio

from fixtures.chunks import MULTI_EVENT_CHUNKS, PLAN_SAMPLE_CHUNKS

from sse_inspector.replay import (
    PlaybackController,
    ScheduledEvent,
    VirtualClock,
    replay_chunks,
)
from sse_inspector.ui import SSEInspectorApp


def _run(coro):
    return asyncio.run(coro)


def test_s13_speed_two_halves_wait_and_keeps_original_times():
    now = {"v": 0}

    class Source:
        def now_us(self) -> int:
            return now["v"]

    events = [ScheduledEvent(0, 180_000), ScheduledEvent(1, 420_000)]
    clock = VirtualClock(source=Source())
    controller = PlaybackController(events=events, clock=clock)
    controller.set_speed(2.0)
    # 原间隔 240ms，2 倍速下真实等待约 120ms。
    now["v"] = 90_000
    assert [e.index for e in controller.due_events()] == [0]
    now["v"] = 210_000
    assert [e.index for e in controller.due_events()] == [1]
    # 事件原始时间不变。
    assert [(e.index, e.t_us) for e in events] == [(0, 180_000), (1, 420_000)]


def test_s13_pause_does_not_advance_playback():
    now = {"v": 0}

    class Source:
        def now_us(self) -> int:
            return now["v"]

    clock = VirtualClock(source=Source())
    controller = PlaybackController(events=[ScheduledEvent(0, 100_000)], clock=clock)
    now["v"] = 50_000
    controller.pause()
    now["v"] = 500_000
    assert controller.due_events() == []
    controller.resume()
    now["v"] = 550_000
    assert [e.index for e in controller.due_events()] == [0]


def test_s13_step_only_reveals_one_event_in_multi_event_chunk():
    async def scenario():
        app = SSEInspectorApp(replay=replay_chunks(list(MULTI_EVENT_CHUNKS)))
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("n")
            assert [e.data for e in app.visible_events()] == ["A"]
            await pilot.press("n")
            assert [e.data for e in app.visible_events()] == ["A", "B"]
        return True

    assert _run(scenario()) is True


def test_s13_original_time_unchanged_after_speed_and_step():
    from sse_inspector.ui.playback import PlaybackPanel

    replay = replay_chunks(list(PLAN_SAMPLE_CHUNKS))
    original = [(e.index, e.source.t_us) for e in replay.events]
    events = [ScheduledEvent(e.index, e.source.t_us) for e in replay.events]
    panel = PlaybackPanel(PlaybackController(events=events))
    panel.speed_up()
    panel.step()
    panel.step()
    assert panel.view.speed == 2.0
    assert panel.view.revealed == 2
    # 变速与单步都不改动事件的原始时间。
    assert [(e.index, e.source.t_us) for e in replay.events] == original


def test_s13_play_advances_events_over_real_time_and_stops_at_end():
    async def scenario():
        app = SSEInspectorApp(replay=replay_chunks(list(PLAN_SAMPLE_CHUNKS)))
        async with app.run_test() as pilot:
            await pilot.pause()
            # 初始暂停：等一段时间也不应出现事件。
            await asyncio.sleep(0.2)
            assert app.visible_events() == []
            await pilot.press("space")
            await asyncio.sleep(0.25)
            assert [e.data for e in app.visible_events()] == ["A"]
            await asyncio.sleep(0.35)
            assert [e.data for e in app.visible_events()] == ["A", "B"]
            assert app.state.playback_running is False
        return True

    assert _run(scenario()) is True


def test_s13_single_step_detail_does_not_leak_future_content():
    from sse_inspector.parsing import Chunk

    raw = (
        b'data: {"choices":[{"index":0,"delta":{"content":"A"}}]}\n\n'
        b'data: {"choices":[{"index":0,"delta":{"content":"B"}}]}\n\n'
    )
    replay = replay_chunks([Chunk(1, 1_000, raw)], mode="chat")

    async def scenario():
        app = SSEInspectorApp(replay=replay)
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("n")
            detail = str(app.query_one("#detail").render())
            assert "Content[0]: A" in detail
            assert "Content[0]: AB" not in detail
            await pilot.press("n")
            detail2 = str(app.query_one("#detail").render())
            assert "Content[0]: AB" in detail2
        return True

    assert _run(scenario()) is True
