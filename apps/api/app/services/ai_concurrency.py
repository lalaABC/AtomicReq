"""全系统智能体多用户并发控制：全局原型槽位排队、忙时自适应并发与同步调用闸门。"""

from __future__ import annotations

import asyncio
import os
import threading
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager


def _env_int(name: str, default: int, *, low: int, high: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return max(low, min(high, int(raw)))
    except ValueError:
        return default


# 同时运行的最大原型生成任务数；超出时有序排队而不是一起打穿 CPU 与模型限流。
MAX_CONCURRENT_PROTOTYPE_RUNS = _env_int("MAX_CONCURRENT_PROTOTYPE_RUNS", 4, low=1, high=16)
# 同步智能体（工时估算、资产成长、闭环审核、需求文档）允许同时在途的最大子进程数。
MAX_CONCURRENT_SYNC_AGENTS = _env_int("MAX_CONCURRENT_SYNC_AGENTS", 8, low=1, high=32)


def adaptive_page_concurrency(active_prototype_runs: int, default_concurrency: int = 5) -> int:
    """闲时跑满单次并发，多用户同时生成时主动降流防 429 与进程风暴。"""
    if active_prototype_runs <= 1:
        return max(1, default_concurrency)
    if active_prototype_runs == 2:
        return min(default_concurrency, 3)
    return min(default_concurrency, 2)


class _PrototypeCoordinator:
    """按事件循环维护活跃原型任务计数与并发闸门（支持后台硬规则动态调整上限）。"""

    def __init__(self, limit: int | None = None) -> None:
        self._fixed_limit = limit
        self._lock = threading.Lock()
        self._states: dict[asyncio.AbstractEventLoop, tuple[asyncio.Condition, list[int]]] = {}

    def _effective_limit(self) -> int:
        if self._fixed_limit is not None:
            return max(1, int(self._fixed_limit))
        try:
            from app.services import guard_rules

            return max(1, min(16, int(guard_rules.get_int("prototype.maxConcurrentRuns"))))
        except Exception:  # noqa: BLE001 - 规则不可用时安全回退默认上限
            return MAX_CONCURRENT_PROTOTYPE_RUNS

    def _state(self) -> tuple[asyncio.Condition, list[int]]:
        loop = asyncio.get_running_loop()
        with self._lock:
            pair = self._states.get(loop)
            if pair is None:
                # list[0]=active, list[1]=waiting
                pair = (asyncio.Condition(), [0, 0])
                self._states[loop] = pair
            return pair

    def pressure(self) -> tuple[bool, int]:
        """返回 `(当前是否已满需要排队, 预计前方排队数)`。"""
        try:
            _cond, counters = self._state()
        except RuntimeError:
            return False, 0
        limit = self._effective_limit()
        is_busy = counters[0] >= limit
        ahead = max(1, (counters[0] - limit) + counters[1] + 1) if is_busy else 0
        return is_busy, ahead

    @asynccontextmanager
    async def slot(
        self,
        *,
        default_concurrency: int = 5,
    ) -> AsyncIterator[tuple[int, int]]:
        """获取一个原型并发槽位，返回 `(waiting_ahead, page_concurrency)`。"""
        cond, counters = self._state()
        waiting_ahead = 0
        async with cond:
            limit = self._effective_limit()
            if counters[0] >= limit:
                waiting_ahead = max(1, (counters[0] - limit) + counters[1] + 1)
                counters[1] += 1
                try:
                    while counters[0] >= self._effective_limit():
                        await cond.wait()
                finally:
                    counters[1] = max(0, counters[1] - 1)
            counters[0] += 1
            active_now = counters[0]
        try:
            page_conc = adaptive_page_concurrency(active_now, default_concurrency)
            yield waiting_ahead, page_conc
        finally:
            async with cond:
                counters[0] = max(0, counters[0] - 1)
                cond.notify(1)


_prototype_coordinator = _PrototypeCoordinator()
_sync_agent_semaphore = threading.BoundedSemaphore(MAX_CONCURRENT_SYNC_AGENTS)


def prototype_slot_pressure() -> tuple[bool, int]:
    """查询当前原型槽位是否已满及预计排队数。"""
    return _prototype_coordinator.pressure()


@asynccontextmanager
async def prototype_run_slot(
    default_concurrency: int = 5,
) -> AsyncIterator[tuple[int, int]]:
    """为原型运行申请全局槽位，并在进入执行时给出自适应页级并发数。"""
    async with _prototype_coordinator.slot(default_concurrency=default_concurrency) as info:
        yield info


@contextmanager
def sync_agent_slot() -> Iterator[None]:
    """限制同时在途的同步智能体子进程数，避免突发并发把机器或网关打穿。"""
    _sync_agent_semaphore.acquire()
    try:
        yield
    finally:
        _sync_agent_semaphore.release()
