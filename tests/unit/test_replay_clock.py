"""虚拟时钟与回放控制器：暂停、变速、单步与到期处理。"""

from __future__ import annotations

from sse_inspector.replay import (
    PlaybackController,
    ScheduledEvent,
    VirtualClock,
    schedule_for_tests,
)


def test_virtual_clock_pause_does_not_count_as_played_time():
    now = {"v": 0}

    class Source:
        def now_us(self) -> int:
            return now["v"]

    clock = VirtualClock(source=Source())
    now["v"] = 1_000_000
    assert clock.now_us() == 1_000_000
    clock.pause()
    now["v"] = 5_000_000
    assert clock.now_us() == 1_000_000
    clock.resume()
    now["v"] = 6_000_000
    assert clock.now_us() == 2_000_000


def test_virtual_clock_speed_changes_from_current_progress():
    now = {"v": 0}

    class Source:
        def now_us(self) -> int:
            return now["v"]

    clock = VirtualClock(source=Source())
    now["v"] = 1_000_000
    clock.set_speed(2.0)
    now["v"] = 1_500_000
    assert clock.now_us() == 2_000_000
    clock.set_speed(0.5)
    now["v"] = 2_500_000
    assert clock.now_us() == 2_500_000


def test_playback_controller_reveals_all_due_without_skipping():
    events = [
        ScheduledEvent(0, 100),
        ScheduledEvent(1, 200),
        ScheduledEvent(2, 300),
    ]
    controller = PlaybackController(events=events)
    assert [e.index for e in controller.due_events(now_us=350)] == [0, 1, 2]
    assert controller.remaining() == 0


def test_playback_controller_step_reveals_one_event_at_a_time():
    events = [
        ScheduledEvent(0, 100),
        ScheduledEvent(1, 100),
        ScheduledEvent(2, 200),
    ]
    controller = PlaybackController(events=events)
    first = controller.step()
    assert first is not None and first.index == 0
    second = controller.step()
    assert second is not None and second.index == 1
    assert controller.remaining() == 1

def test_playback_speed_halves_wait_but_keeps_original_offsets():
    events = [ScheduledEvent(0, 180_000), ScheduledEvent(1, 420_000)]
    now = {"v": 0}

    class Source:
        def now_us(self) -> int:
            return now["v"]

    clock = VirtualClock(source=Source())
    controller = PlaybackController(events=events, clock=clock)
    controller.set_speed(2.0)
    now["v"] = 90_000
    assert [e.index for e in controller.due_events()] == [0]
    assert schedule_for_tests(events) == [(0, 180_000), (1, 420_000)]
    now["v"] = 120_000
    assert controller.wait_until_next_us() == 180_000
