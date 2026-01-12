"""HTTPX 异步流与记录队列：字节块转为带序号与相对微秒的 Chunk。"""

from __future__ import annotations

import asyncio

from sse_inspector.parsing import Chunk
from sse_inspector.transport import ChunkStream


class _FakeSource:
    def __init__(self, blocks: list[bytes], yield_gap: bool = False) -> None:
        self._blocks = blocks
        self._yield_gap = yield_gap

    async def aiter_bytes(self):
        for block in self._blocks:
            if self._yield_gap:
                await asyncio.sleep(0)
            yield block


def _run(coro):
    return asyncio.run(coro)


def test_chunks_are_numbered_from_one_with_relative_time():
    ticks = {"v": 0}

    def clock_ns() -> int:
        return ticks["v"]

    async def scenario():
        stream = ChunkStream(
            _FakeSource([b"data: A\n\n", b"data: B\n\n"]), clock_ns=clock_ns
        )
        out: list[Chunk] = []
        ticks["v"] = 1_000_000
        async for chunk in stream.chunks():
            out.append(chunk)
            ticks["v"] += 500_000
        return out

    chunks = _run(scenario())
    assert [c.seq for c in chunks] == [1, 2]
    assert [c.data for c in chunks] == [b"data: A\n\n", b"data: B\n\n"]
    assert chunks[0].t_us == 1_000
    assert chunks[1].t_us >= chunks[0].t_us


def test_empty_blocks_are_skipped():
    async def scenario():
        stream = ChunkStream(_FakeSource([b"", b"data: A\n\n", b""]))
        return [c async for c in stream.chunks()]

    chunks = _run(scenario())
    assert len(chunks) == 1
    assert chunks[0].seq == 1


def test_stop_drains_received_chunks_and_stops_reading_source():
    class _BlockingSource:
        def __init__(self) -> None:
            self.reads = 0

        async def aiter_bytes(self):
            self.reads += 1
            yield b"a"
            self.reads += 1
            yield b"b"
            await asyncio.sleep(30)
            yield b"c"

    async def scenario():
        source = _BlockingSource()
        stream = ChunkStream(source)
        out = []
        async for chunk in stream.chunks():
            out.append(chunk)
            stream.stop()
        return out, source

    chunks, source = _run(scenario())
    # 已收到的块仍被排空；停止取消网络等待后不再读取来源。
    assert [c.data for c in chunks] == [b"a", b"b"]
    assert [c.seq for c in chunks] == [1, 2]
    assert source.reads == 2
