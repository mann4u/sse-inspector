"""录制文件的按需载入与偏移索引。

长记录不整体留在内存：索引只保存每行的字节偏移、记录类型与块序号，
需要某条记录时再按偏移读取该行。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .format import decode_record


@dataclass(frozen=True)
class LineIndex:
    """一行记录的索引条目。"""

    line_no: int
    byte_offset: int
    kind: str
    seq: int | None = None


@dataclass
class RecordingIndex:
    """录制文件的偏移索引，支持按需读取单行。"""

    path: Path
    entries: list[LineIndex] = field(default_factory=list)
    total_bytes: int = 0

    @classmethod
    def build(cls, path: str | Path) -> RecordingIndex:
        file_path = Path(path)
        entries: list[LineIndex] = []
        offset = 0
        line_no = 0
        with file_path.open("rb") as handle:
            for raw in handle:
                line_no += 1
                text = raw.decode("utf-8", "replace").rstrip("\n")
                kind, seq = _peek_kind(text)
                entries.append(
                    LineIndex(
                        line_no=line_no,
                        byte_offset=offset,
                        kind=kind,
                        seq=seq,
                    )
                )
                offset += len(raw)
        return cls(path=file_path, entries=entries, total_bytes=offset)

    def chunk_entries(self) -> list[LineIndex]:
        return [e for e in self.entries if e.kind == "chunk"]

    def read_line(self, entry: LineIndex) -> str:
        """按索引偏移只读取该行，不载入整个文件。"""
        with self.path.open("rb") as handle:
            handle.seek(entry.byte_offset)
            raw = handle.readline()
        return raw.decode("utf-8", "replace").rstrip("\n")

    def read_record(self, entry: LineIndex):
        return decode_record(self.read_line(entry))


def _peek_kind(line: str) -> tuple[str, int | None]:
    """轻量判断行类型与块序号；不解析 Base64 内容。"""
    try:
        obj = json.loads(line)
    except json.JSONDecodeError:
        return "invalid", None
    if not isinstance(obj, dict):
        return "invalid", None
    kind = obj.get("kind")
    if kind == "chunk" and isinstance(obj.get("seq"), int):
        return "chunk", obj["seq"]
    if kind in ("start", "end"):
        return kind, None
    return "invalid", None
