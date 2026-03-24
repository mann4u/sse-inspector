"""Textual Pilot 测试：按键、焦点与视图切换。"""

from __future__ import annotations

import asyncio

from fixtures.chunks import MULTI_EVENT_CHUNKS, PLAN_SAMPLE_CHUNKS

from sse_inspector.replay import replay_chunks
from sse_inspector.ui import SSEInspectorApp


def _run(coro):
    return asyncio.run(coro)


def _app(chunks):
    return SSEInspectorApp(replay=replay_chunks(list(chunks)))


def test_pilot_step_key_reveals_one_event_at_a_time():
    async def scenario():
        app = _app(PLAN_SAMPLE_CHUNKS)
        async with app.run_test() as pilot:
            await pilot.pause()
            assert app.visible_events() == []
            await pilot.press("n")
            assert [e.data for e in app.visible_events()] == ["A"]
            await pilot.press("n")
            assert [e.data for e in app.visible_events()] == ["A", "B"]
        return True

    assert _run(scenario()) is True


def test_pilot_same_chunk_multiple_events_step_one_by_one():
    async def scenario():
        app = _app(MULTI_EVENT_CHUNKS)
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("n")
            assert [e.data for e in app.visible_events()] == ["A"]
            await pilot.press("n")
            assert [e.data for e in app.visible_events()] == ["A", "B"]
        return True

    assert _run(scenario()) is True


def test_pilot_space_toggles_play_and_speed_keys():
    async def scenario():
        app = _app(PLAN_SAMPLE_CHUNKS)
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("space")
            assert app.state.playback_running is True
            await pilot.press("space")
            assert app.state.playback_running is False
            await pilot.press("plus")
            assert app.state.speed == 2.0
            await pilot.press("minus")
            assert app.state.speed == 1.0
        return True

    assert _run(scenario()) is True


def test_pilot_arrow_keys_move_selection_without_revealing():
    async def scenario():
        app = _app(PLAN_SAMPLE_CHUNKS)
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("n")
            await pilot.press("n")
            assert len(app.visible_events()) == 2
            await pilot.press("up")
            assert app.state.selected_index == 0
            assert len(app.visible_events()) == 2
            await pilot.press("down")
            assert app.state.selected_index == 1
            assert len(app.visible_events()) == 2
        return True

    assert _run(scenario()) is True


def test_pilot_status_and_detail_render():
    async def scenario():
        app = _app(PLAN_SAMPLE_CHUNKS)
        async with app.run_test() as pilot:
            await pilot.pause()
            await pilot.press("n")
            await pilot.press("n")
            status = str(app.query_one("#status").render())
            detail = str(app.query_one("#detail").render())
            assert "SSE Inspector" in status
            assert "mode: SSE" in status
            assert "Source: chunks" in detail
        return True

    assert _run(scenario()) is True
