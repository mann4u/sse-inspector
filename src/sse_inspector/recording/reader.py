"""录制文件的读取、校验与损坏前缀恢复。

读取时原文件只读；遇到序号跳跃、末行损坏或未知版本时，
仅回放可靠的连续前缀并报告位置。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from .format import (
    FORMAT_VERSION,
    ChunkRecord,
    EndRecord,
    RecordFormatError,
    StartRecord,
    decode_record,
)

# 文件层面的状态（与网络状态、模型响应状态分开）
STATUS_COMPLETE = "complete"
STATUS_MISSING_END = "missing_end"
STATUS_CORRUPT = "corrupt"
STATUS_UNSUPPORTED_VERSION = "unsupported_version"


@dataclass
class RecordingLoad:
    """读取结果：可靠连续前缀 + 文件层面状态与错误位置。"""

    status: str
    start: StartRecord | None = None
    chunks: list[ChunkRecord] = field(default_factory=list)
    end: EndRecord | None = None
    error_line: int | None = None
    message: str | None = None

    @property
    def ok(self) -> bool:
        return self.status == STATUS_COMPLETE

    @property
    def chunk_count(self) -> int:
        return len(self.chunks)


def load_recording(path: str | os.PathLike) -> RecordingLoad:
    """读取录制文件，返回可靠连续前缀与文件状态。不修改原文件。"""
    file_path = Path(path)
    try:
        raw_lines = file_path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return RecordingLoad(
            status=STATUS_CORRUPT,
            error_line=1,
            message=f"文件不存在：{file_path}",
        )
    except OSError as exc:
        return RecordingLoad(
            status=STATUS_CORRUPT,
            error_line=1,
            message=f"无法读取文件：{exc}",
        )
    return parse_recording_lines(raw_lines)


def parse_recording_lines(lines: list[str]) -> RecordingLoad:
    """解析 JSONL 行列表。空文件视为损坏，未知版本单独标记。"""
    if not lines:
        return RecordingLoad(
            status=STATUS_CORRUPT, error_line=1, message="文件为空，缺少 start 记录"
        )

    try:
        first = decode_record(lines[0])
    except RecordFormatError as exc:
        return RecordingLoad(
            status=STATUS_CORRUPT, error_line=1, message=f"首行损坏：{exc}"
        )
    if not isinstance(first, StartRecord):
        return RecordingLoad(
            status=STATUS_CORRUPT,
            error_line=1,
            message="首行必须是 start 记录",
        )
    if first.v != FORMAT_VERSION:
        return RecordingLoad(
            status=STATUS_UNSUPPORTED_VERSION,
            start=first,
            error_line=1,
            message=f"不支持的录制格式版本：{first.v}（当前支持 {FORMAT_VERSION}）",
        )

    chunks: list[ChunkRecord] = []
    end: EndRecord | None = None
    last_t = 0
    last_seq = 0

    for line_no, line in enumerate(lines[1:], start=2):
        if line.strip() == "":
            return RecordingLoad(
                status=STATUS_CORRUPT,
                start=first,
                chunks=chunks,
                end=end,
                error_line=line_no,
                message="出现空行",
            )
        try:
            record = decode_record(line)
        except RecordFormatError as exc:
            return RecordingLoad(
                status=STATUS_CORRUPT,
                start=first,
                chunks=chunks,
                end=end,
                error_line=line_no,
                message=f"第 {line_no} 行损坏：{exc}",
            )
        if isinstance(record, StartRecord):
            return RecordingLoad(
                status=STATUS_CORRUPT,
                start=first,
                chunks=chunks,
                end=end,
                error_line=line_no,
                message=f"第 {line_no} 行出现重复的 start 记录",
            )
        if end is not None:
            return RecordingLoad(
                status=STATUS_CORRUPT,
                start=first,
                chunks=chunks,
                end=end,
                error_line=line_no,
                message=f"第 {line_no} 行位于结束记录之后",
            )
        if isinstance(record, EndRecord):
            if record.count != len(chunks):
                return RecordingLoad(
                    status=STATUS_CORRUPT,
                    start=first,
                    chunks=chunks,
                    end=record,
                    error_line=line_no,
                    message=(
                        f"第 {line_no} 行结束记录的块数 {record.count} "
                        f"与实际块数 {len(chunks)} 不匹配"
                    ),
                )
            if record.t_us < last_t:
                return RecordingLoad(
                    status=STATUS_CORRUPT,
                    start=first,
                    chunks=chunks,
                    end=record,
                    error_line=line_no,
                    message=f"第 {line_no} 行结束记录的时间早于最后一块",
                )
            end = record
            continue
        # chunk
        if record.seq != last_seq + 1:
            return RecordingLoad(
                status=STATUS_CORRUPT,
                start=first,
                chunks=chunks,
                end=end,
                error_line=line_no,
                message=(
                    f"第 {line_no} 行序号跳跃：期望 {last_seq + 1}，收到 {record.seq}"
                ),
            )
        if record.t_us < last_t:
            return RecordingLoad(
                status=STATUS_CORRUPT,
                start=first,
                chunks=chunks,
                end=end,
                error_line=line_no,
                message=f"第 {line_no} 行时间倒退",
            )
        chunks.append(record)
        last_seq = record.seq
        last_t = record.t_us

    if end is None:
        return RecordingLoad(
            status=STATUS_MISSING_END,
            start=first,
            chunks=chunks,
            message="缺少结束记录，仅回放已写入的连续前缀",
        )
    return RecordingLoad(status=STATUS_COMPLETE, start=first, chunks=chunks, end=end)
