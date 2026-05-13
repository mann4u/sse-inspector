"""敏感信息隔离：录制与日志不出现合成标记或密钥。

录制文件只保存响应与必要元数据；通用 GET 不携带模型凭据。
"""

from __future__ import annotations

# 常见的密钥/认证字段名
SECRET_KEYS = (
    "authorization",
    "api_key",
    "apikey",
    "x-api-key",
    "bearer ",
    "sk-",
)


def contains_secret(text: str, extra_secrets: tuple[str, ...] = ()) -> bool:
    """检查文本中是否出现密钥或合成标记。"""
    lowered = text.lower()
    if any(key in lowered for key in SECRET_KEYS):
        return True
    return any(secret and secret in text for secret in extra_secrets)


def redact_text(text: str, secrets: tuple[str, ...] = ()) -> str:
    """把密钥与合成标记替换为占位符，用于日志输出。"""
    out = text
    for secret in secrets:
        if secret:
            out = out.replace(secret, "***")
    return out
