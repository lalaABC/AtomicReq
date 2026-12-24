"""原型生成运行的内存态：保存已产生的事件、订阅队列与子进程/任务句柄。"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field


@dataclass
class RunStreamState:
    run_id: str
    prototype_id: str
    tenant_id: str
    mode: str
    events: list[str] = field(default_factory=list)
    subscribers: set[asyncio.Queue[str | None]] = field(default_factory=set)
    finished: bool = False
    cancelled: bool = False
    proc: asyncio.subprocess.Process | None = None
    task: asyncio.Task[None] | None = None
    loop: asyncio.AbstractEventLoop | None = None
    created_at: float = field(default_factory=time.monotonic)
    finished_at: float | None = None

    def publish(self, sse_chunk: str) -> None:
        if not sse_chunk:
            return
        self.events.append(sse_chunk)
        for q in list(self.subscribers):
            q.put_nowait(sse_chunk)

    def finish(self) -> None:
        if self.finished:
            return
        self.finished = True
        self.finished_at = time.monotonic()
        for q in list(self.subscribers):
            q.put_nowait(None)

    def snapshot_and_subscribe(self) -> tuple[list[str], asyncio.Queue[str | None] | None]:
        history = list(self.events)
        if self.finished:
            return history, None
        q: asyncio.Queue[str | None] = asyncio.Queue()
        self.subscribers.add(q)
        return history, q
