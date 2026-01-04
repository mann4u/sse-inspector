"""请求构造：简易输入与 JSON 导入，发送前预览。

简易输入构造一条用户消息；JSON 文件导入保留模型、历史和工具声明。
错误定位到字段或行列；若文件声明非流式，提示改动并等用户确认，原文件保持不变。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

# 错误定位到字段或行列
DEFAULT_MODEL_PLACEHOLDER = "<model>"


@dataclass
class RequestDraft:
    """发送前的请求草稿。"""

    service: str
    model: str
    stream: bool
    messages: list[dict] = field(default_factory=list)
    tools: list[dict] | None = None
    extra: dict = field(default_factory=dict)
    stream_changed: bool = False

    def body(self) -> dict:
        payload: dict = {
            "model": self.model,
            "stream": self.stream,
            "messages": self.messages,
        }
        if self.tools:
            payload["tools"] = self.tools
        payload.update(self.extra)
        return payload


@dataclass(frozen=True)
class RequestError:
    """请求输入错误：定位到字段或行列。"""

    message: str
    field: str | None = None
    line: int | None = None
    column: int | None = None

    def describe(self) -> str:
        where = []
        if self.field:
            where.append(f"字段 {self.field}")
        if self.line is not None:
            where.append(f"第 {self.line} 行")
        if self.column is not None:
            where.append(f"第 {self.column} 列")
        prefix = "，".join(where)
        return f"{prefix}：{self.message}" if prefix else self.message


class RequestBuildError(ValueError):
    def __init__(self, error: RequestError) -> None:
        super().__init__(error.describe())
        self.error = error


def simple_request(
    prompt: str,
    model: str = DEFAULT_MODEL_PLACEHOLDER,
    service: str = "chat",
    stream: bool = True,
) -> RequestDraft:
    """简易输入：构造一条用户消息。"""
    text = prompt.strip()
    if not text:
        raise RequestBuildError(RequestError("提示词不能为空", field="messages"))
    return RequestDraft(
        service=service,
        model=model,
        stream=stream,
        messages=[{"role": "user", "content": text}],
    )


def load_json_request(path: str | Path, service: str = "chat") -> RequestDraft:
    """JSON 文件导入：保留模型、历史与工具声明，原文件保持不变。"""
    file_path = Path(path)
    try:
        raw = file_path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise RequestBuildError(
            RequestError(f"文件不存在：{file_path}")
        ) from exc
    except OSError as exc:
        raise RequestBuildError(
            RequestError(f"无法读取文件：{exc}")
        ) from exc
    return parse_json_request(raw, service=service)


def parse_json_request(raw: str, service: str = "chat") -> RequestDraft:
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RequestBuildError(
            RequestError(
                f"JSON 解析失败：{exc.msg}",
                line=exc.lineno,
                column=exc.colno,
            )
        ) from exc
    if not isinstance(obj, dict):
        raise RequestBuildError(
            RequestError("请求体必须是 JSON 对象", field="<root>")
        )
    model = obj.get("model")
    if not isinstance(model, str) or not model.strip():
        raise RequestBuildError(
            RequestError("缺少字符串字段 model", field="model")
        )
    messages = obj.get("messages")
    if not isinstance(messages, list):
        raise RequestBuildError(
            RequestError("缺少数组字段 messages", field="messages")
        )
    for i, message in enumerate(messages):
        if not isinstance(message, dict):
            raise RequestBuildError(
                RequestError("消息必须是对象", field=f"messages[{i}]")
            )
        if "role" not in message:
            raise RequestBuildError(
                RequestError("消息缺少 role", field=f"messages[{i}].role")
            )
    tools = obj.get("tools")
    if tools is not None and not isinstance(tools, list):
        raise RequestBuildError(
            RequestError("tools 必须是数组", field="tools")
        )

    stream = obj.get("stream", False)
    if not isinstance(stream, bool):
        raise RequestBuildError(
            RequestError("stream 必须是布尔值", field="stream")
        )
    stream_changed = False
    if not stream:
        # 文件声明非流式：提示改动并等用户确认，原文件保持不变。
        stream_changed = True
        stream = True

    extra = {
        k: v
        for k, v in obj.items()
        if k not in ("model", "messages", "tools", "stream")
    }
    return RequestDraft(
        service=service,
        model=model,
        stream=stream,
        messages=messages,
        tools=tools,
        extra=extra,
        stream_changed=stream_changed,
    )
