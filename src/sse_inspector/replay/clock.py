"""虚拟时钟与回放调度。

暂停不计入已播放时长，变速从当前进度重新计时。
回放只依据录制文件中的原始时间偏移与倍率，不访问网络。
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol


class ClockSource(Protocol):
    """可注入的时间源，便于测试确定性调度。"""

    def now_us(self) -> int:
        """返回当前时间的微秒数。"""
        raise NotImplementedError


class MonotonicClock:
    """真实单调时钟（微秒）。"""

    def now_us(self) -> int:
        return time.monotonic_ns() // 1000


class VirtualClock:
    """可控的虚拟时钟，支持暂停与变速。

    以 (锚点真实时间, 锚点虚拟时间, 倍率) 表示进度：
    未暂停时虚拟时间 = 锚点虚拟时间 + (真实时间 - 锚点真实时间) * 倍率。
    暂停时虚拟时间冻结在锚点值。
    """

    def __init__(self, source: ClockSource | None = None) -> None:
        self._source: ClockSource = source or MonotonicClock()
        self._speed = 1.0
        self._anchor_real_us = self._source.now_us()
        self._anchor_virtual_us = 0
        self._paused = False

    @property
    def speed(self) -> float:
        return self._speed

    @property
    def paused(self) -> bool:
        return self._paused

    def now_us(self) -> int:
        if self._paused:
            return self._anchor_virtual_us
        delta = max(0, self._source.now_us() - self._anchor_real_us)
        return self._anchor_virtual_us + int(delta * self._speed)

    def pause(self) -> None:
        if not self._paused:
            self._anchor_virtual_us = self.now_us()
            self._anchor_real_us = self._source.now_us()
            self._paused = True

    def resume(self) -> None:
        if self._paused:
            self._anchor_real_us = self._source.now_us()
            self._paused = False

    def set_speed(self, speed: float) -> None:
        """变速：以当前虚拟进度为基准重新计时。"""
        if speed <= 0:
            raise ValueError("倍率必须大于 0")
        current = self.now_us()
        self._speed = float(speed)
        self._anchor_virtual_us = current
        self._anchor_real_us = self._source.now_us()


@dataclass(frozen=True)
class ScheduledEvent:
    """带时间偏移的事件，回放调度只关心偏移。"""

    index: int
    t_us: int


@dataclass
class PlaybackController:
    """按原始时间偏移逐步揭示事件。"""

    events: list[ScheduledEvent]
    clock: VirtualClock = field(default_factory=VirtualClock)
    revealed: int = 0

    def start(self) -> None:
        self.clock = VirtualClock()
        self.revealed = 0

    def due_events(self, now_us: int | None = None) -> list[ScheduledEvent]:
        """返回当前虚拟时间已到期的事件（按序全部返回，不跳过）。"""
        now = self.clock.now_us() if now_us is None else now_us
        out: list[ScheduledEvent] = []
        while self.revealed < len(self.events):
            event = self.events[self.revealed]
            if event.t_us <= now:
                out.append(event)
                self.revealed += 1
            else:
                break
        return out

    def step(self) -> ScheduledEvent | None:
        """单步：只揭示下一条事件，即使同块内有多个事件。"""
        if self.revealed >= len(self.events):
            return None
        event = self.events[self.revealed]
        self.revealed += 1
        return event

    def remaining(self) -> int:
        return max(0, len(self.events) - self.revealed)

    def pause(self) -> None:
        self.clock.pause()

    def resume(self) -> None:
        self.clock.resume()

    def set_speed(self, speed: float) -> None:
        self.clock.set_speed(speed)

    def is_paused(self) -> bool:
        return self.clock.paused

    def wait_until_next_us(self) -> int | None:
        """距离下一条事件还需等待的虚拟微秒；没有下一条返回 None。"""
        if self.revealed >= len(self.events):
            return None
        next_event = self.events[self.revealed]
        return max(0, next_event.t_us - self.clock.now_us())


def schedule_for_tests(events: list[ScheduledEvent]) -> list[tuple[int, int]]:
    """辅助：返回每条的绝对偏移，供测试核对原时间不变。"""
    return [(e.index, e.t_us) for e in events]


def with_fake_clock(
    events: list[ScheduledEvent], now_fn: Callable[[], int]
) -> PlaybackController:
    """用注入的时间源构造回放控制器，便于确定性测试。"""

    class _Source:
        def now_us(self) -> int:
            return now_fn()

    clock = VirtualClock(source=_Source())
    return PlaybackController(events=events, clock=clock)
