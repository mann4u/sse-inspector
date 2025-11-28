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
from .writer import RecordingWriteError, RecordingWriter

__all__ = [
    "FORMAT_VERSION",
    "REASON_COMPLETED",
    "REASON_ERROR",
    "REASON_USER_STOP",
    "ChunkRecord",
    "EndRecord",
    "RecordFormatError",
    "RecordingWriteError",
    "RecordingWriter",
    "StartRecord",
    "decode_record",
    "encode_chunk",
    "encode_end",
    "encode_start",
]
