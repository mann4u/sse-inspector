"""窄窗口布局与分页载入。

窄窗口可单独打开详情，按 Esc 返回原位置；长记录分页载入，
限制内存中保留的原文，录制文件仍保留全部已收到的内容。
"""

from __future__ import annotations

from dataclasses import dataclass

# 窄窗口阈值（列）
NARROW_WIDTH = 60
DEFAULT_PAGE_SIZE = 50


@dataclass(frozen=True)
class WindowLayout:
    width: int
    height: int

    @property
    def narrow(self) -> bool:
        return self.width < NARROW_WIDTH

    @property
    def show_detail_inline(self) -> bool:
        return not self.narrow


@dataclass
class PageWindow:
    """分页窗口：只保留当前页的事件。"""

    total: int
    page_size: int = DEFAULT_PAGE_SIZE
    page: int = 0

    def __post_init__(self) -> None:
        self.page = max(0, min(self.page, self.page_count - 1))

    @property
    def page_count(self) -> int:
        if self.total <= 0:
            return 1
        return (self.total + self.page_size - 1) // self.page_size

    @property
    def start(self) -> int:
        return self.page * self.page_size

    @property
    def end(self) -> int:
        return min(self.total, self.start + self.page_size)

    @property
    def indices(self) -> list[int]:
        return list(range(self.start, self.end))

    def next_page(self) -> int:
        self.page = min(self.page_count - 1, self.page + 1)
        return self.page

    def prev_page(self) -> int:
        self.page = max(0, self.page - 1)
        return self.page

    def page_for_index(self, index: int) -> int:
        if self.total <= 0:
            return 0
        return max(0, min(self.page_count - 1, index // self.page_size))


def scroll_detail_position(selected: int, current_offset: int, total: int) -> int:
    """滚动到旧事件后返回原位置：选中行索引保持不变。"""
    if total <= 0:
        return 0
    return max(0, min(total - 1, selected))


def memory_guard(max_in_memory: int, total: int) -> int:
    """限制内存中保留的原文条数。"""
    return min(max_in_memory, total)
