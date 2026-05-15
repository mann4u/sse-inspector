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
  sse-inspector record <URL>          发起流式请求并写入录制文件
  sse-inspector replay <录制文件>    离线回放一份 JSONL 录制
  sse-inspector info <录制文件>      查看录制文件状态与事件摘要
  sse-inspector demo <输出目录>      生成两份演示录制（无需密钥）
  sse-inspector --version            显示版本

按键（回放界面）：
  [Space] 播放/暂停  [N] 单步  [+/-] 倍速  [D] 详情  [Q] 返回
"""


def _cmd_record(args: argparse.Namespace) -> int:
    from .record import run_record
    from .requests import (
        RequestBuildError,
        load_json_request,
        simple_request,
    )
    from .transport import auth_headers_from_env

    mode = args.mode
    draft = None
    if mode == "chat":
        try:
            if args.request_json:
                draft = load_json_request(args.request_json)
            elif args.prompt:
                draft = simple_request(args.prompt, model=args.model or "<model>")
            else:
                print(
                    "chat 模式需要 --request <文件> 或 --prompt <提示词>",
                    file=sys.stderr,
                )
                return 2
        except RequestBuildError as exc:
            print(f"请求构造失败：{exc}", file=sys.stderr)
            return 2
        if draft.stream_changed:
            print(
                "注意：请求文件声明非流式，已改为流式录制；原文件保持不变。",
                file=sys.stderr,
            )
    headers = auth_headers_from_env() if mode == "chat" else {}
    try:
        outcome = run_record(
            args.url,
            args.out,
            mode=mode,
            draft=draft,
            headers=headers,
            read_timeout=args.read_timeout,
        )
    except KeyboardInterrupt:
        print("已停止录制，已写入结束记录。", file=sys.stderr)
        return 130
    except OSError as exc:
        print(f"无法写入录制：{exc}", file=sys.stderr)
        return 2
    result = outcome.result
    print(f"录制文件：{outcome.path}")
    print(f"状态：{outcome.end_reason}")
    if result.status_code is not None:
        print(f"HTTP：{result.status_code}")
    print(
        f"块数：{outcome.session.chunks_written}    事件数：{outcome.session.events_seen}"
    )
    if outcome.end_reason != "completed":
        if result.failure is not None:
            print(f"原因：{result.failure.description}", file=sys.stderr)
        return 1
    return 0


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
    p_record = sub.add_parser("record", help="发起流式请求并写入录制文件")
    p_record.add_argument("url")
    p_record.add_argument("--out", required=True, help="输出录制文件（JSONL）")
    p_record.add_argument("--mode", choices=("chat", "sse"), default="chat")
    p_record.add_argument("--request", dest="request_json", help="JSON 请求文件")
    p_record.add_argument("--prompt", help="简易输入提示词")
    p_record.add_argument("--model", help="简易输入使用的模型名")
    p_record.add_argument("--read-timeout", type=float, default=30.0)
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
    if args.command == "record":
        return _cmd_record(args)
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
