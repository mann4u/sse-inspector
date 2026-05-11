"""通用 SSE 增量解析（依据 WHATWG EventSource 事件流解释规则）。

只接收数据块与结束信号，不感知网络、文件或界面。
跨块保留未完成的 UTF-8 字符、半行与待判定的回车；处理开头 BOM 与
CRLF / LF / CR 三种换行；空行触发事件分发，多行 data 以换行合并。
"""

from __future__ import annotations

import bisect
from collections.abc import Iterable

from .models import Chunk, Comment, Residual, SourceRange, SSEEvent


class SSEParser:
    """增量 SSE 解析器。所有字节流消费者共用这一份实现。"""

    def __init__(self) -> None:
        self._decoder = _Utf8StreamDecoder()
        self._bom_checked = False
        self._line_buf: str = ""
        self._pending_cr = False

        self._event: str | None = None
        self._data: list[str] | None = None
        self._id: str | None = None
        self._retry: str | None = None

        self._field_lines: list[str] = []
        self._event_start_offset: int | None = None
        self._event_start_seq: int | None = None

        self._offset = 0
        self._line_start = 0
        self._seq = 0
        self._t_us = 0
        self._chunk_starts: list[int] = []
        self._chunk_ends: list[int] = []
        self._chunk_seqs: list[int] = []

        self._events: list[SSEEvent] = []
        self._comments: list[Comment] = []
        self._next_index = 0

    # ---------------------------------------------------------------- 输入

    def feed(self, chunk: Chunk) -> None:
        """喂入一个字节块；其内部所有完整事件立即可取。"""
        self._seq = chunk.seq
        self._t_us = chunk.t_us
        self._chunk_starts.append(self._offset)
        self._chunk_ends.append(self._offset + len(chunk.data))
        self._chunk_seqs.append(chunk.seq)
        text = self._decoder.decode(chunk.data)
        if not text:
            return
        if not self._bom_checked:
            self._bom_checked = True
            text = text.removeprefix("\ufeff")
        self._consume_text(text)

    def finish(self) -> Residual:
        """结束输入，返回尚未分发的残片。可重复调用。"""
        tail = self._decoder.flush()
        if tail:
            self._bom_checked = True
            self._consume_text(tail)
        if self._pending_cr:
            self._pending_cr = False
            self._process_line()
        partial = self._line_buf
        self._line_buf = ""
        if self._event_start_offset is not None:
            start = self._event_start_offset
            seq_start = self._event_start_seq or self._seq
        elif partial:
            start = self._line_start
            seq_start = self._seq_at(self._line_start)
        else:
            start = self._offset
            seq_start = self._seq
        return Residual(
            fields=tuple(self._field_lines),
            partial_line=partial,
            start_offset=start,
            end_offset=self._offset,
            seq_start=seq_start,
            seq_end=self._seq,
        )

    # ---------------------------------------------------------------- 读取

    @property
    def events(self) -> list[SSEEvent]:
        return list(self._events)

    @property
    def comments(self) -> list[Comment]:
        return list(self._comments)

    def take_events(self) -> list[SSEEvent]:
        """取出并清空自上次调用以来产生的事件。"""
        out, self._events = self._events, []
        return out

    def take_comments(self) -> list[Comment]:
        out, self._comments = self._comments, []
        return out

    # ---------------------------------------------------------------- 内部

    def _seq_at(self, offset: int) -> int:
        """返回覆盖字节偏移 offset 的块序号（二分查找，避免线性扫描）。"""
        if not self._chunk_starts:
            return self._seq
        index = bisect.bisect_right(self._chunk_starts, offset) - 1
        if index < 0:
            return self._chunk_seqs[0]
        if offset < self._chunk_ends[index]:
            return self._chunk_seqs[index]
        return self._chunk_seqs[-1]

    def _consume_text(self, text: str) -> None:
        for ch in text:
            if self._pending_cr:
                self._pending_cr = False
                if ch == "\n":
                    self._offset += 1
                    self._line_start = self._offset
                    continue
            if ch == "\r":
                self._pending_cr = True
                self._offset += 1
                self._process_line()
            elif ch == "\n":
                self._offset += 1
                self._process_line()
            else:
                if not self._line_buf:
                    self._line_start = self._offset
                self._line_buf += ch
                self._offset += len(ch.encode("utf-8"))

    def _process_line(self) -> None:
        line = self._line_buf
        self._line_buf = ""
        if line == "":
            self._dispatch()
            return
        line_start = self._line_start
        if self._event_start_offset is None:
            self._event_start_offset = line_start
            self._event_start_seq = self._seq_at(line_start)
        self._field_lines.append(line)
        if line.startswith(":"):
            self._comments.append(
                Comment(
                    text=line[1:].lstrip(" "),
                    raw=line,
                    offset=line_start,
                    seq=self._seq_at(line_start),
                    t_us=self._t_us,
                )
            )
            return
        if ":" in line:
            field, value = line.split(":", 1)
            value = value.removeprefix(" ")
        else:
            field, value = line, ""
        self._apply_field(field, value)

    def _apply_field(self, field: str, value: str) -> None:
        if field == "data":
            if self._data is None:
                self._data = []
            self._data.append(value)
        elif field == "event":
            self._event = value
        elif field == "id":
            if "\x00" not in value:
                self._id = value
        elif field == "retry" and value.isdigit():
            self._retry = value

    def _dispatch(self) -> None:
        if self._data is not None:
            self._events.append(
                SSEEvent(
                    index=self._next_index,
                    event=self._event or "message",
                    data="\n".join(self._data),
                    id=self._id,
                    source=SourceRange(
                        start_offset=self._event_start_offset or 0,
                        end_offset=self._offset,
                        seq_start=self._event_start_seq or self._seq,
                        seq_end=self._seq,
                        t_us=self._t_us,
                    ),
                )
            )
        if self._events and self._events[-1].index == self._next_index:
            self._next_index += 1
        self._event = None
        self._data = None
        self._retry = None
        self._field_lines = []
        self._event_start_offset = None
        self._event_start_seq = None


class _Utf8StreamDecoder:
    """按字节流增量解码 UTF-8，不完整字符留待后续块补齐。"""

    def __init__(self) -> None:
        self._buf = b""

    def decode(self, data: bytes) -> str:
        if not data:
            return ""
        self._buf += data
        out = self._buf.decode("utf-8", "replace")
        # 只在末尾残留的字节可能是不完整字符，保留它；其余非法序列已替换。
        keep = self._incomplete_tail_len(self._buf)
        if keep:
            out = out[: len(out) - 1] if out.endswith("\ufffd") else out
            self._buf = self._buf[-keep:]
        else:
            self._buf = b""
        return out

    def flush(self) -> str:
        if not self._buf:
            return ""
        rest, self._buf = self._buf, b""
        return rest.decode("utf-8", "replace")

    @staticmethod
    def _incomplete_tail_len(buf: bytes) -> int:
        # 最多检查末尾 3 个字节，判断是否构成未完成的 UTF-8 序列。
        max_tail = min(3, len(buf))
        for n in range(max_tail, 0, -1):
            tail = buf[-n:]
            if _is_incomplete_utf8(tail):
                return n
        return 0


def _is_incomplete_utf8(tail: bytes) -> bool:
    b0 = tail[0]
    if 0xC2 <= b0 <= 0xDF:
        need, seen = 2, len(tail)
    elif 0xE0 <= b0 <= 0xEF:
        need, seen = 3, len(tail)
    elif 0xF0 <= b0 <= 0xF4:
        need, seen = 4, len(tail)
    else:
        return False
    if seen >= need:
        return False
    # 后续字节必须是 10xxxxxx，否则不是可补齐的合法前缀。
    return all(0x80 <= b <= 0xBF for b in tail[1:])


def parse_chunks(
    chunks: Iterable[Chunk],
) -> tuple[list[SSEEvent], list[Comment], Residual]:
    """一次性解析整组字节块，返回事件、注释与残片。"""
    parser = SSEParser()
    for chunk in chunks:
        parser.feed(chunk)
    residual = parser.finish()
    return parser.events, parser.comments, residual
