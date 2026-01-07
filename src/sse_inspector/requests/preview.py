"""发送前预览：展示服务、模型、流式选项与最终请求体。

预览不含密钥；认证信息只在传输层从环境变量读取，不进入请求草稿。
"""

from __future__ import annotations

from dataclasses import dataclass

from .builder import RequestDraft

# 预览中绝不出现的字段名（仅防御性检查）
SENSITIVE_KEYS = frozenset(
    {"authorization", "api_key", "apikey", "x-api-key", "cookie", "set-cookie"}
)


@dataclass(frozen=True)
class RequestPreview:
    service: str
    model: str
    stream: bool
    body: dict
    stream_changed: bool
    redacted_fields: tuple[str, ...] = ()

    def lines(self) -> list[str]:
        out = [
            f"服务：{self.service}",
            f"模型：{self.model}",
            f"流式：{'是' if self.stream else '否'}",
            "请求体：",
            _pretty(self.body),
        ]
        if self.stream_changed:
            out.append(
                "注意：原文件声明非流式，已提示改为流式并等待确认；原文件保持不变。"
            )
        if self.redacted_fields:
            out.append("已隐藏敏感字段：" + "、".join(self.redacted_fields))
        return out


def _pretty(obj: object, indent: int = 2) -> str:
    import json

    return json.dumps(obj, ensure_ascii=False, indent=indent)


def build_preview(draft: RequestDraft) -> RequestPreview:
    """构造发送前预览；敏感字段不进入预览。"""
    body = draft.body()
    redacted = _redact_sensitive(body)
    return RequestPreview(
        service=draft.service,
        model=draft.model,
        stream=draft.stream,
        body=body,
        stream_changed=draft.stream_changed,
        redacted_fields=tuple(sorted(redacted)),
    )


def _redact_sensitive(obj: object, found: set[str] | None = None) -> set[str]:
    if found is None:
        found = set()
    if isinstance(obj, dict):
        for key, value in list(obj.items()):
            if str(key).lower() in SENSITIVE_KEYS:
                found.add(str(key))
                obj[key] = "***"
            else:
                _redact_sensitive(value, found)
    elif isinstance(obj, list):
        for item in obj:
            _redact_sensitive(item, found)
    return found
