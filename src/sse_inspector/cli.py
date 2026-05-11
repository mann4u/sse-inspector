"""命令入口：打开录制文件进入回放，或生成演示录制。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .recording import (
    FORMAT_VERSION,
    ChunkRecord,
    EndRecord,
    RecordingWriter,
    StartRecord,
    load_recording,
)
from .replay import replay_file

HELP_TEXT = """sse-inspector — 终端内录制、分析与离线回放 SSE 事件流

用法：
  sse-inspector replay <录制文件>    离线回放一份 JSONL 录制
  sse-inspector info <录制文件>      查看录制文件状态与事件摘要
  sse-inspector demo <输出目录>      生成两份演示录制（无需密钥）
  sse-inspector --version            显示版本

按键（回放界面）：
  [Space] 播放/暂停  [N] 单步  [+/-] 倍速  [Q] 返回
"""


def _cmd_replay(path: str) -> int:
    from .ui import SSEInspectorApp

    replay = replay_file(path)
    if replay.load.start is None:
        print(f"无法打开录制：{replay.load.message}", file=sys.stderr)
        return 2
    app = SSEInspectorApp(replay=replay)
    app.run()
    return 0


def _cmd_info(path: str) -> int:
    load = load_recording(path)
    replay = replay_file(path)
    print(f"文件：{path}")
    print(f"状态：{load.status}")
    if load.start is not None:
        print(f"模式：{load.start.mode}    版本：{load.start.v}")
    print(f"块数：{load.chunk_count}    事件数：{replay.event_count}")
    if replay.gap_us is not None:
        print(f"事件间隔：{replay.gap_us // 1000} ms")
    if load.end is not None:
        print(f"结束原因：{load.end.reason}")
    if replay.timing is not None:
        for line in replay.timing.lines():
            print(line)
    if load.message:
        print(f"提示：{load.message}")
    return 0


def _cmd_demo(out_dir: str) -> int:
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    sse_path = target / "demo-sse.jsonl"
    writer = RecordingWriter(sse_path)
    writer.start(StartRecord(v=FORMAT_VERSION, mode="sse", http=200))
    writer.append_chunk(ChunkRecord(1, 180_000, b"data: A\n\ndat"))
    writer.append_chunk(ChunkRecord(2, 420_000, b"a: B\n\n"))
    writer.finish(EndRecord(t_us=3_420_000, reason="user_stop", count=2))

    chat_path = target / "demo-chat.jsonl"
    writer = RecordingWriter(chat_path)
    writer.start(
        StartRecord(v=FORMAT_VERSION, mode="chat", http=200, model="demo-model")
    )
    payloads = [
        '{"choices":[{"index":0,"delta":{"content":"你好"}}]}',
        '{"choices":[{"index":0,"delta":{"content":"，世界"}}]}',
        '{"choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}',
    ]
    for i, payload in enumerate(payloads, 1):
        writer.append_chunk(
            ChunkRecord(i, i * 200_000, ("data: " + payload + "\n\n").encode())
        )
    writer.append_chunk(ChunkRecord(4, 800_000, b"data: [DONE]\n\n"))
    writer.finish(EndRecord(t_us=900_000, reason="completed", count=4))
    print(f"已生成：{sse_path}")
    print(f"已生成：{chat_path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="sse-inspector",
        add_help=True,
        description="终端内录制、分析与离线回放 SSE 事件流",
    )
    parser.add_argument("--version", action="store_true", help="显示版本")
    sub = parser.add_subparsers(dest="command")
    p_replay = sub.add_parser("replay", help="离线回放录制文件")
    p_replay.add_argument("path")
    p_info = sub.add_parser("info", help="查看录制文件摘要")
    p_info.add_argument("path")
    p_demo = sub.add_parser("demo", help="生成演示录制")
    p_demo.add_argument("out_dir")
    args = parser.parse_args(argv)

    if args.version:
        print(f"sse-inspector {__version__}")
        return 0
    if args.command == "replay":
        return _cmd_replay(args.path)
    if args.command == "info":
        return _cmd_info(args.path)
    if args.command == "demo":
        return _cmd_demo(args.out_dir)
    print(HELP_TEXT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
