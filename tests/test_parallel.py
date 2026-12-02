"""Tests for the bounded fan-out helper, including an overlap assertion.

The overlap test is the guardrail that keeps Phase 3's parallelism from silently
regressing to sequential: it fails if concurrent tasks stop overlapping in time.
"""

from __future__ import annotations

import threading
import time

from utils.parallel import map_bounded, run_all


def test_map_bounded_preserves_order() -> None:
    assert map_bounded(lambda x: x * 2, [1, 2, 3, 4], workers=4) == [2, 4, 6, 8]


def test_run_all_preserves_order() -> None:
    assert run_all([lambda: 1, lambda: 2, lambda: 3], workers=3) == [1, 2, 3]


def test_workers_one_is_sequential() -> None:
    intervals: list[tuple[float, float]] = []
    lock = threading.Lock()

    def task(_x: int) -> int:
        start = time.monotonic()
        time.sleep(0.05)
        end = time.monotonic()
        with lock:
            intervals.append((start, end))
        return 0

    map_bounded(task, [1, 2, 3], workers=1)
    # Sequential: each interval starts at/after the previous one ends.
    ordered = sorted(intervals)
    for (_, prev_end), (next_start, _) in zip(ordered, ordered[1:], strict=False):
        assert next_start >= prev_end - 0.01


def test_tasks_overlap_when_parallel() -> None:
    intervals: list[tuple[float, float]] = []
    lock = threading.Lock()

    def task(_x: int) -> int:
        start = time.monotonic()
        time.sleep(0.1)
        end = time.monotonic()
        with lock:
            intervals.append((start, end))
        return 0

    t0 = time.monotonic()
    map_bounded(task, list(range(4)), workers=4)
    wall = time.monotonic() - t0

    # 4 tasks x 0.1s would be 0.4s sequential; concurrent should be well under.
    assert wall < 0.25, f"expected overlap, wall={wall:.3f}s"

    # And at least one pair of intervals genuinely overlaps in time.
    overlaps = any(
        a_start < b_end and b_start < a_end
        for i, (a_start, a_end) in enumerate(intervals)
        for j, (b_start, b_end) in enumerate(intervals)
        if i < j
    )
    assert overlaps, "expected at least two tasks to overlap in time"
