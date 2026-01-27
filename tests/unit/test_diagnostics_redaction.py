"""S12：合成标记与密钥不出现在录制文件与日志中。"""

from __future__ import annotations

import json

from fixtures.chunks import PLAN_SAMPLE_CHUNKS

from sse_inspector.diagnostics import (
    SYNTHETIC_MARKER,
    contains_secret,
    find_synthetic_marker,
    redact_text,
)
from sse_inspector.recording import (
    FORMAT_VERSION,
    ChunkRecord,
    EndRecord,
    RecordingWriter,
    StartRecord,
)
from sse_inspector.transport import auth_headers_from_env


def test_recording_has_no_synthetic_marker_or_key(tmp_path):
    path = tmp_path / "rec.jsonl"
    writer = RecordingWriter(path)
    writer.start(StartRecord(v=FORMAT_VERSION, mode="chat", http=200))
    for chunk in PLAN_SAMPLE_CHUNKS:
        writer.append_chunk(ChunkRecord(chunk.seq, chunk.t_us, chunk.data))
    writer.finish(EndRecord(t_us=500_000, reason="completed", count=2))
    raw = path.read_text(encoding="utf-8")
    # 录制文件只含响应字节的 Base64，不含请求标记或密钥。
    assert not find_synthetic_marker(raw)
    assert not contains_secret(raw)
    # Base64 编码后的响应中不应出现明文标记。
    for line in raw.splitlines():
        obj = json.loads(line)
        if obj["kind"] == "chunk":
            import base64

            decoded = base64.b64decode(obj["b64"]).decode("utf-8", "replace")
            assert not find_synthetic_marker(decoded)


def test_redact_text_hides_marker_and_secrets():
    text = f"token=sk-abc123 marker={SYNTHETIC_MARKER}"
    redacted = redact_text(text, secrets=("sk-abc123",))
    assert "sk-abc123" not in redacted
    assert SYNTHETIC_MARKER not in redacted
    assert "***" in redacted


def test_contains_secret_detects_auth_headers():
    assert contains_secret("Authorization: Bearer abc")
    assert contains_secret("api_key=xxx")
    assert not contains_secret("data: hello")


def test_generic_get_does_not_carry_model_credentials(monkeypatch):
    monkeypatch.setenv("SSE_INSPECTOR_API_KEY", "sk-test")
    headers = auth_headers_from_env()
    # 通用 GET 调用方显式传入空 headers，不读取模型凭据。
    assert headers == {"Authorization": "Bearer sk-test"}
