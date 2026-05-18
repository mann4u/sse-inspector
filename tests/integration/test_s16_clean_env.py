"""S16 验收：干净环境安装，分别打开两种示例，无需密钥完成离线演示。"""

from __future__ import annotations

import shutil
import subprocess
import sys

import pytest

from sse_inspector.cli import main
from sse_inspector.replay import replay_file


def test_s16_demo_recordings_open_offline_without_keys(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("SSE_INSPECTOR_API_KEY", raising=False)
    assert main(["demo", str(tmp_path)]) == 0
    capsys.readouterr()

    sse = tmp_path / "demo-sse.jsonl"
    chat = tmp_path / "demo-chat.jsonl"

    sse_replay = replay_file(sse)
    assert [e.data for e in sse_replay.events] == ["A", "B"]
    assert sse_replay.gap_us == 240_000
    assert sse_replay.load.end is not None
    assert sse_replay.load.end.reason == "user_stop"

    chat_replay = replay_file(chat)
    assert chat_replay.chat is not None
    assert chat_replay.chat.contents[0].text == "你好，世界"
    assert chat_replay.chat.outcome().status == "normal"
    assert chat_replay.load.status == "complete"

    assert main(["info", str(sse)]) == 0
    out = capsys.readouterr().out
    assert "事件数：2" in out


def test_s16_help_matches_key_bindings(capsys):
    assert main([]) == 0
    out = capsys.readouterr().out
    # 帮助说明与按键一致
    for token in ("[Space]", "[N]", "[+/-]", "[D]", "[Q]"):
        assert token in out


@pytest.mark.skipif(
    shutil.which("uv") is None, reason="需要 uv 才能验证干净环境安装"
)
def test_s16_clean_env_install_and_run(tmp_path):
    venv = tmp_path / "venv"
    subprocess.run(
        ["uv", "venv", "--python", sys.executable, str(venv)],
        check=True,
        capture_output=True,
    )
    py = str(venv / "bin" / "python")
    subprocess.run(
        ["uv", "pip", "install", "--python", py, "-r", "requirements.lock"],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["uv", "pip", "install", "--python", py, "--no-deps", "-e", "."],
        check=True,
        capture_output=True,
    )
    demo_dir = tmp_path / "demos"
    out = subprocess.run(
        [py, "-m", "sse_inspector.cli", "demo", str(demo_dir)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    assert "demo-sse.jsonl" in out
    info = subprocess.run(
        [py, "-m", "sse_inspector.cli", "info", str(demo_dir / "demo-sse.jsonl")],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    assert "complete" in info
