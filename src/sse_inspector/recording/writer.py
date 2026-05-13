"""录制文件的写入：逐行追加，先写临时文件，完整写入结束记录后再改名。"""

from __future__ import annotations

import contextlib
import os
from pathlib import Path

from .format import (
    ChunkRecord,
    EndRecord,
    StartRecord,
    encode_chunk,
    encode_end,
    encode_start,
)


class RecordingWriteError(OSError):
    """写入录制文件失败；携带最后写入位置。"""

    def __init__(
        self, message: str, last_written_seq: int = 0, line_no: int = 0
    ) -> None:
        super().__init__(message)
        self.last_written_seq = last_written_seq
        self.line_no = line_no

    @property
    def position(self) -> str:
        return f"最后写入块 {self.last_written_seq}（第 {self.line_no} 行）"


class RecordingWriter:
    """逐行追加的 JSONL 录制写入器。"""

    def __init__(self, path: str | os.PathLike) -> None:
        self.path = Path(path)
        self._tmp_path = self.path.with_name(self.path.name + ".tmp")
        self._file = None
        self._count = 0
        self._last_seq = 0
        self._last_t = 0
        self._closed = False
        self._started = False
        self._line_no = 0

    def start(self, record: StartRecord) -> None:
        if self._started:
            raise RecordingWriteError("start 记录只能写入一次")
        try:
            # 逐行追加需要长期持有文件句柄，不能每次重开。
            self._file = self._tmp_path.open("w", encoding="utf-8")
        except OSError as exc:
            raise RecordingWriteError(f"无法创建录制文件：{exc}") from exc
        self._write_line(encode_start(record))
        self._started = True

    def append_chunk(self, record: ChunkRecord) -> None:
        if not self._started:
            raise RecordingWriteError("必须先写入 start 记录")
        if record.seq != self._last_seq + 1:
            raise RecordingWriteError(
                f"序号不连续：期望 {self._last_seq + 1}，收到 {record.seq}"
            )
        if record.t_us < self._last_t:
            raise RecordingWriteError("时间不能倒退")
        self._write_line(encode_chunk(record))
        self._last_seq = record.seq
        self._last_t = record.t_us
        self._count += 1

    def finish(self, record: EndRecord) -> None:
        if not self._started:
            raise RecordingWriteError("必须先写入 start 记录")
        if record.count != self._count:
            raise RecordingWriteError(
                f"结束记录块数不匹配：已写入 {self._count}，收到 {record.count}"
            )
        self._write_line(encode_end(record))
        self._close_and_rename()

    def abort(self) -> None:
        """放弃写入并删除临时文件，不产生半成品录制。"""
        if self._file is not None and not self._file.closed:
            self._file.close()
        self._file = None
        self._closed = True
        with contextlib.suppress(FileNotFoundError):
            self._tmp_path.unlink()

    def _write_line(self, line: str) -> None:
        if self._file is None:
            raise RecordingWriteError("录制文件未打开", self._last_seq, self._line_no)
        try:
            self._file.write(line + "\n")
            self._file.flush()
            self._line_no += 1
        except OSError as exc:
            raise RecordingWriteError(
                f"写入录制文件失败：{exc}", self._last_seq, self._line_no
            ) from exc

    def _close_and_rename(self) -> None:
        if self._file is None:
            raise RecordingWriteError("录制文件未打开")
        try:
            self._file.flush()
            os.fsync(self._file.fileno())
            self._file.close()
            os.replace(self._tmp_path, self.path)
        except OSError as exc:
            raise RecordingWriteError(f"完成录制文件失败：{exc}") from exc
        finally:
            self._closed = True

    @property
    def count(self) -> int:
        return self._count

    @property
    def last_written_seq(self) -> int:
        return self._last_seq

    @property
    def line_no(self) -> int:
        return self._line_no

    def close_partial(self) -> None:
        """关闭底层句柄但保留临时文件，供前缀恢复（异常中断场景）。"""
        if self._file is not None and not self._file.closed:
            self._file.close()
