"""播放控制：空格暂停/继续、N 单步、+/- 倍速。"""

from __future__ import annotations

from dataclasses import dataclass

from ..replay import PlaybackController, ScheduledEvent

MIN_SPEED = 0.25
MAX_SPEED = 16.0


@dataclass
class PlaybackView:
    """界面可见的播放状态。"""

    speed: float = 1.0
    paused: bool = True
    revealed: int = 0
    total: int = 0

    @property
    def label(self) -> str:
        state = "Paused" if self.paused else f"{self.speed:.1f}x"
        return state

    @property
    def finished(self) -> bool:
        return self.revealed >= self.total


class PlaybackPanel:
    """把按键映射到回放控制器，不直接触碰网络或文件。"""

    def __init__(self, controller: PlaybackController) -> None:
        self.controller = controller
        # 回放初始为暂停：虚拟时钟从按下播放的时刻开始计时。
        self.controller.pause()
        self.view = PlaybackView(total=len(controller.events))

    def toggle_play(self) -> PlaybackView:
        if self.view.paused:
            self.controller.resume()
            self.view.paused = False
        else:
            self.controller.pause()
            self.view.paused = True
        return self.view

    def step(self) -> ScheduledEvent | None:
        event = self.controller.step()
        if event is not None:
            self.view.revealed = event.index + 1
        return event

    def speed_up(self) -> float:
        self.view.speed = min(MAX_SPEED, self.view.speed * 2.0)
        self.controller.set_speed(self.view.speed)
        return self.view.speed

    def speed_down(self) -> float:
        self.view.speed = max(MIN_SPEED, self.view.speed / 2.0)
        self.controller.set_speed(self.view.speed)
        return self.view.speed

    def due(self, now_us: int | None = None) -> list[ScheduledEvent]:
        due = self.controller.due_events(now_us)
        if due:
            self.view.revealed = max(self.view.revealed, due[-1].index + 1)
        return due
