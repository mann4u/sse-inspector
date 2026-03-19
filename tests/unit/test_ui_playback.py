"""播放控制：空格暂停/继续、N 单步、+/- 倍速，同块多事件。"""

from __future__ import annotations

from fixtures.chunks import MULTI_EVENT_CHUNKS, PLAN_SAMPLE_CHUNKS

from sse_inspector.replay import PlaybackController, ScheduledEvent
from sse_inspector.ui.playback import MAX_SPEED, MIN_SPEED, PlaybackPanel


def _events_from(chunks):
    from sse_inspector.replay import replay_chunks

    replay = replay_chunks(list(chunks))
    return [ScheduledEvent(e.index, e.source.t_us) for e in replay.events]


def test_space_toggles_pause_and_resume():
    panel = PlaybackPanel(PlaybackController(events=_events_from(PLAN_SAMPLE_CHUNKS)))
    assert panel.view.paused is True
    panel.toggle_play()
    assert panel.view.paused is False
    panel.toggle_play()
    assert panel.view.paused is True


def test_step_reveals_one_event_even_when_chunk_has_multiple():
    panel = PlaybackPanel(PlaybackController(events=_events_from(MULTI_EVENT_CHUNKS)))
    first = panel.step()
    assert first is not None and first.index == 0
    assert panel.view.revealed == 1
    second = panel.step()
    assert second is not None and second.index == 1
    assert panel.view.revealed == 2


def test_speed_up_and_down_are_bounded():
    panel = PlaybackPanel(PlaybackController(events=_events_from(PLAN_SAMPLE_CHUNKS)))
    panel.speed_up()
    assert panel.view.speed == 2.0
    assert panel.view.label == "Paused"
    for _ in range(10):
        panel.speed_down()
    assert panel.view.speed == MIN_SPEED
    for _ in range(10):
        panel.speed_up()
    assert panel.view.speed == MAX_SPEED


def test_due_reveals_all_expired_without_skipping():
    panel = PlaybackPanel(PlaybackController(events=_events_from(PLAN_SAMPLE_CHUNKS)))
    due = panel.due(now_us=500_000)
    assert [e.index for e in due] == [0, 1]
    assert panel.view.finished is True
