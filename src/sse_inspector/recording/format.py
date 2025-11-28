"""录制文件（JSONL，版本 1）的记录模型与编解码。

文件逐行追加，首行为 start，中间为 chunk，末行为 end。
只保存响应与必要元数据，不保存请求正文、提示词、密钥或认证头。
"""

from __future__ import annotations

import base64
import binascii
import json
from dataclasses import dataclass

FORMAT_VERSION = 1
VALID_MODES = ("sse", "chat")
VALID_UNITS = ("us",)

REASON_USER_STOP = "user_stop"
REASON_COMPLETED = "completed"
REASON_ERROR = "error"


@dataclass(frozen=True)
class StartRecord:
    """首行记录：版本、模式、HTTP 状态、时间单位与可选元数据。"""

    v: int
    mode: str
    http: int | None = None
    unit: str = "us"
    model: str | None = None
    model_source: str | None = None
    source: str | None = None

    def to_json(self) -> dict:
        obj: dict = {"kind": "start", "v": self.v, "mode": self.mode}
        if self.http is not None:
            obj["http"] = self.http
        obj["unit"] = self.unit
        if self.model:
            obj["model"] = self.model
        if self.model_source:
            obj["model_source"] = self.model_source
        if self.source:
            obj["source"] = self.source
        return obj


@dataclass(frozen=True)
class ChunkRecord:
    """一个数据块：从 1 开始的序号、相对微秒、Base64 编码的响应体字节。"""

    seq: int
    t_us: int
    data: bytes

    def to_json(self) -> dict:
        return {
            "kind": "chunk",
            "seq": self.seq,
            "t": self.t_us,
            "b64": base64.b64encode(self.data).decode("ascii"),
        }


@dataclass(frozen=True)
class EndRecord:
    """结束记录：结束偏移、停止原因与已写入块数。"""

    t_us: int
    reason: str
    count: int

    def to_json(self) -> dict:
        return {
            "kind": "end",
            "t": self.t_us,
            "reason": self.reason,
            "count": self.count,
        }


def encode_start(record: StartRecord) -> str:
    return json.dumps(record.to_json(), ensure_ascii=False, separators=(",", ":"))


def encode_chunk(record: ChunkRecord) -> str:
    return json.dumps(record.to_json(), ensure_ascii=False, separators=(",", ":"))


def encode_end(record: EndRecord) -> str:
    return json.dumps(record.to_json(), ensure_ascii=False, separators=(",", ":"))


class RecordFormatError(ValueError):
    """单行内容不符合格式约定。"""


def decode_record(line: str) -> StartRecord | ChunkRecord | EndRecord:
    """解码一行 JSONL 记录；字段缺失或类型不符时抛出 RecordFormatError。"""
    try:
        obj = json.loads(line)
    except json.JSONDecodeError as exc:
        raise RecordFormatError(f"JSON 解析失败：{exc.msg}") from exc
    if not isinstance(obj, dict):
        raise RecordFormatError("记录不是 JSON 对象")
    kind = obj.get("kind")
    if kind == "start":
        return _decode_start(obj)
    if kind == "chunk":
        return _decode_chunk(obj)
    if kind == "end":
        return _decode_end(obj)
    raise RecordFormatError(f"未知的记录类型：{kind!r}")


def _decode_start(obj: dict) -> StartRecord:
    version = obj.get("v")
    if not isinstance(version, int):
        raise RecordFormatError("start 记录缺少整数版本号 v")
    mode = obj.get("mode")
    if not isinstance(mode, str) or mode not in VALID_MODES:
        raise RecordFormatError(f"start 记录的 mode 非法：{mode!r}")
    unit = obj.get("unit", "us")
    if unit not in VALID_UNITS:
        raise RecordFormatError(f"未知时间单位：{unit!r}")
    http = obj.get("http")
    if http is not None and not isinstance(http, int):
        raise RecordFormatError("start 记录的 http 必须是整数")
    return StartRecord(
        v=version,
        mode=mode,
        http=http,
        unit=unit,
        model=_optional_str(obj.get("model")),
        model_source=_optional_str(obj.get("model_source")),
        source=_optional_str(obj.get("source")),
    )


def _decode_chunk(obj: dict) -> ChunkRecord:
    seq = obj.get("seq")
    t_us = obj.get("t")
    if not isinstance(seq, int) or seq < 1:
        raise RecordFormatError("chunk 记录的 seq 必须是从 1 开始的整数")
    if not isinstance(t_us, int) or t_us < 0:
        raise RecordFormatError("chunk 记录的 t 必须是非负整数")
    b64 = obj.get("b64")
    if not isinstance(b64, str):
        raise RecordFormatError("chunk 记录缺少 b64 字符串")
    try:
        data = base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise RecordFormatError("chunk 记录的 b64 无法解码") from exc
    return ChunkRecord(seq=seq, t_us=t_us, data=data)


def _decode_end(obj: dict) -> EndRecord:
    t_us = obj.get("t")
    reason = obj.get("reason")
    count = obj.get("count")
    if not isinstance(t_us, int) or t_us < 0:
        raise RecordFormatError("end 记录的 t 必须是非负整数")
    if not isinstance(reason, str) or not reason:
        raise RecordFormatError("end 记录缺少 reason")
    if not isinstance(count, int) or count < 0:
        raise RecordFormatError("end 记录的 count 必须是非负整数")
    return EndRecord(t_us=t_us, reason=reason, count=count)


def _optional_str(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    raise RecordFormatError("可选文本字段必须是字符串")
