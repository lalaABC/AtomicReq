"""回归测试：AI 并发队列槽位调度、自适应并发度与 L1/L2 资产编码防幻觉校验。"""

from __future__ import annotations

import asyncio
import threading
import time

from app.core.actor import Actor
from app.services import ai_concurrency, ai_requirement_guard


def test_adaptive_page_concurrency_scales_by_active_runs():
    assert ai_concurrency.adaptive_page_concurrency(0) == 5
    assert ai_concurrency.adaptive_page_concurrency(1) == 5
    assert ai_concurrency.adaptive_page_concurrency(2) == 3
    assert ai_concurrency.adaptive_page_concurrency(3) == 2
    assert ai_concurrency.adaptive_page_concurrency(6) == 2


def test_sync_agent_slot_bounds_parallelism(monkeypatch):
    monkeypatch.setattr(ai_concurrency, "_sync_agent_semaphore", threading.BoundedSemaphore(2))
    active = 0
    peak = 0
    lock = threading.Lock()

    def worker() -> None:
        nonlocal active, peak
        with ai_concurrency.sync_agent_slot():
            with lock:
                active += 1
                peak = max(peak, active)
            time.sleep(0.05)
            with lock:
                active -= 1

    threads = [threading.Thread(target=worker) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert peak <= 2


def test_prototype_run_slot_queues_and_adapts(monkeypatch):
    coordinator = ai_concurrency._PrototypeCoordinator(limit=1)
    monkeypatch.setattr(ai_concurrency, "_prototype_coordinator", coordinator)

    async def scenario() -> tuple[int, int, int, int]:
        waited_second = 0
        conc_second = 0
        async with ai_concurrency.prototype_run_slot(default_concurrency=5) as (waited1, conc1):
            assert waited1 == 0
            assert conc1 == 5

            async def waiter() -> None:
                nonlocal waited_second, conc_second
                async with ai_concurrency.prototype_run_slot(default_concurrency=5) as (w2, c2):
                    waited_second = w2
                    conc_second = c2

            task = asyncio.create_task(waiter())
            await asyncio.sleep(0.05)
        await task
        return waited1, conc1, waited_second, conc_second

    w1, c1, w2, c2 = asyncio.run(scenario())
    assert w1 == 0 and c1 == 5
    assert w2 >= 1
    assert c2 == 5


def test_catalog_code_problems_rejects_hallucinated_codes():
    class _FakeExecResult:
        def __init__(self, rows: list[str]) -> None:
            self._rows = rows

        def all(self) -> list[str]:
            return self._rows

    class _FakeSession:
        def __init__(self) -> None:
            self._calls = 0

        def exec(self, _stmt):
            self._calls += 1
            return _FakeExecResult(["SOL-001"] if self._calls == 1 else ["MOD-001"])

    actor = Actor(user_id="u", tenant_id="t", role="admin", email="a@b.c", name="A")
    problems = ai_requirement_guard._catalog_code_problems(
        _FakeSession(),  # type: ignore[arg-type]
        actor,
        {
            "matched_solution_codes": ["SOL-001", "SOL-FAKE"],
            "matched_module_codes": ["MOD-001", "MOD-FAKE"],
        },
    )
    assert len(problems) == 2
    assert any("SOL-FAKE" in p for p in problems)
    assert any("MOD-FAKE" in p for p in problems)


def test_prototype_slot_pressure_reports_busy_state(monkeypatch):
    coordinator = ai_concurrency._PrototypeCoordinator(limit=1)
    monkeypatch.setattr(ai_concurrency, "_prototype_coordinator", coordinator)
    assert ai_concurrency.prototype_slot_pressure() == (False, 0)

    async def scenario() -> tuple[tuple[bool, int], tuple[bool, int]]:
        async with ai_concurrency.prototype_run_slot(default_concurrency=5):
            mid = ai_concurrency.prototype_slot_pressure()
        after = ai_concurrency.prototype_slot_pressure()
        return mid, after

    mid, after = asyncio.run(scenario())
    assert mid == (True, 1)
    assert after == (False, 0)
