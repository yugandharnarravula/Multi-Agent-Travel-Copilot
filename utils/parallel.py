"""Bounded parallel execution for independent I/O-bound work.

The graph's slow nodes (discovery searches, per-place geocoding, Wikimedia
enrichment, per-segment routing) are independent HTTP calls. Running them
through a bounded thread pool collapses wall-clock from sum-of-calls to
roughly max-call while capping concurrency so we stay polite to rate-limited
APIs.

``FANOUT_MAX_WORKERS`` controls the cap process-wide. Setting it to 1 forces
fully sequential execution — used to measure the parallelism speedup on
otherwise identical code (see benchmarks + docs/performance.md).
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import TypeVar

T = TypeVar("T")
R = TypeVar("R")


def max_workers(default: int = 8) -> int:
    try:
        return max(1, int(os.getenv("FANOUT_MAX_WORKERS", str(default))))
    except ValueError:
        return default


def map_bounded(fn: Callable[[T], R], items: Sequence[T], *, workers: int | None = None) -> list[R]:
    """Apply ``fn`` to each item, preserving input order in the results.

    Exceptions raised by ``fn`` propagate (callers are expected to make ``fn``
    degrade gracefully and return a sentinel rather than raise).
    """
    items = list(items)
    if not items:
        return []
    limit = workers if workers is not None else max_workers()
    if limit <= 1 or len(items) == 1:
        return [fn(item) for item in items]
    with ThreadPoolExecutor(max_workers=min(limit, len(items))) as pool:
        return list(pool.map(fn, items))


def run_all(thunks: Iterable[Callable[[], R]], *, workers: int | None = None) -> list[R]:
    """Run a set of zero-arg callables concurrently, preserving order."""
    thunk_list = list(thunks)
    return map_bounded(lambda t: t(), thunk_list, workers=workers)
