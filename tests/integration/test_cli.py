"""命令入口与全新环境安装验证。"""

from __future__ import annotations

import shutil
import subprocess
import sys

import pytest

from sse_inspector.cli import main


def test_cli_version(capsys):
    assert main(["--version"]) == 0
    out = capsys.readouterr().out
    assert "sse-inspector" in out


def test_cli_demo_creates_two_recordings(tmp_path):
    assert main(["demo", str(tmp_path)]) == 0
    sse = tmp_path / "demo-sse.jsonl"
    chat = tmp_path / "demo-chat.jsonl"
    assert sse.exists() and chat.exists()
    assert main(["info", str(sse)]) == 0


def test_cli_info_reports_status(tmp_path, capsys):
    main(["demo", str(tmp_path)])
    code = main(["info", str(tmp_path / "demo-sse.jsonl")])
    out = capsys.readouterr().out
    assert code == 0
    assert "complete" in out
    assert "事件数：2" in out
    assert "240 ms" in out
    assert "user_stop" in out


def test_cli_help_lists_commands(capsys):
    code = main([])
    out = capsys.readouterr().out
    assert code == 0
    assert "replay" in out and "demo" in out
    assert "[N] 单步" in out


def test_cli_replay_bad_file_returns_error(tmp_path, capsys):
    code = main(["replay", str(tmp_path / "missing.jsonl")])
    assert code == 2
    err = capsys.readouterr().err
    assert "无法打开录制" in err


@pytest.mark.skipif(
    shutil.which("uv") is None, reason="需要 uv 才能验证干净环境安装"
)
def test_clean_install_from_lockfile(tmp_path):
    """在干净虚拟环境中按 requirements.lock 安装后可运行命令。"""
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
    out = subprocess.run(
        [py, "-m", "sse_inspector.cli", "--version"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    assert "sse-inspector" in out


def test_cli_info_reports_timing_stats(tmp_path, capsys):
    main(["demo", str(tmp_path)])
    capsys.readouterr()
    code = main(["info", str(tmp_path / "demo-sse.jsonl")])
    out = capsys.readouterr().out
    assert code == 0
    assert "最长块间隔：240 ms" in out
    assert "最后一块到连接结束：3000 ms" in out
