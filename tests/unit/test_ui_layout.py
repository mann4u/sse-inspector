"""窄窗口布局、分页载入与内存限制。"""

from __future__ import annotations

from sse_inspector.ui.layout import (
    DEFAULT_PAGE_SIZE,
    NARROW_WIDTH,
    PageWindow,
    WindowLayout,
    memory_guard,
    scroll_detail_position,
)


def test_narrow_window_opens_detail_separately():
    narrow = WindowLayout(width=NARROW_WIDTH - 1, height=24)
    assert narrow.narrow is True
    assert narrow.show_detail_inline is False
    wide = WindowLayout(width=NARROW_WIDTH + 20, height=40)
    assert wide.narrow is False
    assert wide.show_detail_inline is True


def test_page_window_limits_in_memory_events():
    window = PageWindow(total=100_000, page_size=DEFAULT_PAGE_SIZE)
    assert len(window.indices) == DEFAULT_PAGE_SIZE
    assert window.page_count == 2000
    assert window.start == 0 and window.end == DEFAULT_PAGE_SIZE


def test_page_navigation_and_lookup():
    window = PageWindow(total=120, page_size=50)
    assert window.page_count == 3
    assert window.page_for_index(99) == 1
    assert window.next_page() == 1
    assert window.prev_page() == 0
    assert window.page_for_index(500) == 2


def test_scroll_to_old_event_keeps_selection_stable():
    assert scroll_detail_position(selected=3, current_offset=90, total=100) == 3
    assert scroll_detail_position(selected=-5, current_offset=0, total=0) == 0


def test_memory_guard_never_exceeds_limit():
    assert memory_guard(50, 100_000) == 50
    assert memory_guard(50, 10) == 10
