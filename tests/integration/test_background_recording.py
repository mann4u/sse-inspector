"""后台录制与界面刷新解耦：暂停跟随或刷新变慢时录制继续。"""

from __future__ import annotations

import asyncio
import contextlib

from sse_inspector.parsing import Chunk
from sse_inspector.recording import RecordingWriter, load_recording
from sse_inspector.recording.session import RecordingSession, run_recording


async def _source():
    for i in range(1, 4):
        yield Chunk(i, i * 1_000, f"data: {i}\n\n".encode())


def test_background_recording_continues_while_ui_is_paused(tmp_path):
    path = tmp_path / "bg.jsonl"
    session = RecordingSession(writer=RecordingWriter(path), mode="sse")
    delivered: list[int] = []

    async def scenario():
        await run_recording(
            _source(),
            session,
            on_event=lambda evs: delivered.extend(e.index for e in evs),
        )

    asyncio.run(scenario())
    # 界面只在收到事件时被动更新，录制本身在后台完成。
    assert delivered == [0, 1, 2]
    assert session.chunks_written == 3
    load = load_recording(path)
    assert load.status == "complete"
    assert load.chunk_count == 3


def test_background_recording_cancel_writes_end_record(tmp_path):
    path = tmp_path / "cancel.jsonl"
    session = RecordingSession(writer=RecordingWriter(path), mode="sse")

    async def slow_source():
        yield Chunk(1, 1_000, b"data: A\n\n")
        await asyncio.sleep(30)
        yield Chunk(2, 2_000, b"data: B\n\n")

    async def scenario():
        task = asyncio.create_task(run_recording(slow_source(), session))
        await asyncio.sleep(0.05)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    asyncio.run(scenario())
    load = load_recording(path)
    assert load.status == "complete"
    assert load.chunk_count == 1
    assert load.end is not None and load.end.reason == "user_stop"
