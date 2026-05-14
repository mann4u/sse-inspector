"""录制层：JSONL 录制文件格式、读写、校验与损坏前缀恢复。"""

from .format import (
    FORMAT_VERSION,
    REASON_COMPLETED,
    REASON_ERROR,
    REASON_USER_STOP,
    ChunkRecord,
    EndRecord,
    RecordFormatError,
    StartRecord,
    decode_record,
    encode_chunk,
    encode_end,
    encode_start,
)
from .index import LineIndex, RecordingIndex
from .reader import (
    STATUS_COMPLETE,
    STATUS_CORRUPT,
    STATUS_MISSING_END,
    STATUS_UNSUPPORTED_VERSION,
    RecordingLoad,
    load_recording,
    parse_recording_lines,
)
from .session import RecordingSession, run_recording
from .writer import RecordingWriteError, RecordingWriter

__all__ = [
    "FORMAT_VERSION",
    "REASON_COMPLETED",
    "REASON_ERROR",
    "REASON_USER_STOP",
    "STATUS_COMPLETE",
    "STATUS_CORRUPT",
    "STATUS_MISSING_END",
    "STATUS_UNSUPPORTED_VERSION",
    "ChunkRecord",
    "EndRecord",
    "LineIndex",
    "RecordFormatError",
    "RecordingIndex",
    "RecordingLoad",
    "RecordingSession",
    "RecordingWriteError",
    "RecordingWriter",
    "StartRecord",
    "decode_record",
    "encode_chunk",
    "encode_end",
    "encode_start",
    "load_recording",
    "parse_recording_lines",
    "run_recording",
]
