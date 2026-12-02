"""End-to-end latency benchmark for the travel-planning graph.

Runs the fixed 30-request dataset against whatever the current code does,
records per-node and total latency plus success/fallback signals, and writes a
JSON report under ``benchmarks/results/<label>_<sha>.json``.

The SAME script is used for the Phase 0 baseline (``--label baseline``) and the
Phase 3 post-parallelism run (``--label after``) so the two reports are directly
comparable. No numbers are hard-coded; everything here is measured at run time.

Usage:
    python -m benchmarks.latency_baseline --label baseline
    python -m benchmarks.latency_baseline --label after --async
    python -m benchmarks.latency_baseline --label smoke --limit 1
"""

from __future__ import annotations

import argparse
import asyncio
import inspect
import json
import os
import platform
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median
from typing import Any

from dotenv import load_dotenv

from agent.graph_builder import GraphBuilder
from benchmarks.requests_dataset import REQUESTS
from utils.parallel import max_workers as max_workers_setting

load_dotenv()

NODE_ATTRS = [
    "intake",
    "clarify",
    "discovery",
    "structurer",
    "geocode_and_cluster",
    "day_planner",
    "attraction_details",
    "weather",
    "budget",
    "critic",
    "finalizer",
]

# Per-request accumulator of node wall-time (seconds). Reset before each request.
# Safe for the sequential benchmark loop and for asyncio fan-out within one
# request (single-threaded event loop).
_node_times: dict[str, float] = {}


def _wrap(name: str, fn: Any) -> Any:
    """Wrap a node callable to accumulate its wall-time into ``_node_times``."""
    if inspect.iscoroutinefunction(fn):

        async def awrapped(state: Any) -> Any:
            t0 = time.perf_counter()
            try:
                return await fn(state)
            finally:
                _node_times[name] = _node_times.get(name, 0.0) + (time.perf_counter() - t0)

        return awrapped

    def wrapped(state: Any) -> Any:
        t0 = time.perf_counter()
        try:
            return fn(state)
        finally:
            _node_times[name] = _node_times.get(name, 0.0) + (time.perf_counter() - t0)

    return wrapped


def _git_sha() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    # Nearest-rank percentile.
    rank = max(0, min(len(ordered) - 1, round(pct / 100 * (len(ordered) - 1))))
    return ordered[rank]


def _summarize(values: list[float]) -> dict[str, float | None]:
    if not values:
        return {"count": 0, "p50": None, "p95": None, "mean": None, "min": None, "max": None}
    return {
        "count": len(values),
        "p50": round(median(values), 3),
        "p95": round(_percentile(values, 95) or 0.0, 3),
        "mean": round(mean(values), 3),
        "min": round(min(values), 3),
        "max": round(max(values), 3),
    }


def _graph_input(req: dict[str, Any]) -> dict[str, Any]:
    return {
        "user_query": req["question"],
        "messages": [],
        "duration_days": req["duration_days"],
        "travel_style": req["travel_style"],
        "group_type": req["group_type"],
        "include_budget": req["include_budget"],
        "include_weather": req["include_weather"],
    }


def _count_resolved(payload: dict[str, Any]) -> tuple[int, int]:
    total = 0
    resolved = 0
    for day in payload.get("days", []):
        for item in day.get("items", []):
            total += 1
            if item.get("lat") is not None and item.get("lon") is not None:
                resolved += 1
    return resolved, total


async def _run_one_async(graph: Any, req: dict[str, Any]) -> dict[str, Any]:
    _node_times.clear()
    t0 = time.perf_counter()
    payload: dict[str, Any] = {}
    error = None
    try:
        output = await graph.ainvoke(_graph_input(req))
        payload = output.get("final_payload", {}) or {}
    except Exception as exc:  # benchmark must record, not crash
        error = f"{type(exc).__name__}: {exc}"
    total = time.perf_counter() - t0
    return _record(req, payload, error, total)


def _run_one_sync(graph: Any, req: dict[str, Any]) -> dict[str, Any]:
    _node_times.clear()
    t0 = time.perf_counter()
    payload: dict[str, Any] = {}
    error = None
    try:
        output = graph.invoke(_graph_input(req))
        payload = output.get("final_payload", {}) or {}
    except Exception as exc:  # benchmark must record, not crash
        error = f"{type(exc).__name__}: {exc}"
    total = time.perf_counter() - t0
    return _record(req, payload, error, total)


def _record(req: dict[str, Any], payload: dict[str, Any], error: str | None, total: float) -> dict[str, Any]:
    resolved, place_total = _count_resolved(payload)
    days_produced = len(payload.get("days", []))
    # A plan is only a success if it has real, geocoded content — an empty
    # skeleton (e.g. from a rate-limited upstream) does NOT count.
    success = error is None and days_produced > 0 and resolved > 0
    return {
        "question": req["question"],
        "duration_days": req["duration_days"],
        "success": success,
        "error": error,
        "total_s": round(total, 3),
        "node_s": {k: round(v, 3) for k, v in sorted(_node_times.items())},
        "days_produced": days_produced,
        "places_total": place_total,
        "places_resolved": resolved,
    }


def run(label: str, use_async: bool, limit: int | None, out_dir: Path, provider: str) -> Path:
    # Capture the sha up front so the report is tied to the code under test even
    # if later commits land while a long run is still in flight.
    sha = _git_sha()

    builder = GraphBuilder(model_provider=provider)
    for attr in NODE_ATTRS:
        setattr(builder, attr, _wrap(attr, getattr(builder, attr)))
    graph = builder.build_graph()

    requests = REQUESTS[:limit] if limit else REQUESTS
    records: list[dict[str, Any]] = []

    for i, req in enumerate(requests, 1):
        print(f"[{i}/{len(requests)}] {req['question']} ...", flush=True)
        rec = asyncio.run(_run_one_async(graph, req)) if use_async else _run_one_sync(graph, req)
        status = "ok" if rec["success"] else f"FAIL ({rec['error']})"
        print(f"    -> {rec['total_s']}s  {status}", flush=True)
        records.append(rec)

    totals = [r["total_s"] for r in records]
    successes = [r for r in records if r["success"]]
    success_totals = [r["total_s"] for r in successes]

    per_node: dict[str, dict[str, float | None]] = {}
    for attr in NODE_ATTRS:
        node_vals = [r["node_s"][attr] for r in records if attr in r["node_s"]]
        per_node[attr] = _summarize(node_vals)

    report = {
        "label": label,
        "git_sha": sha,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "async" if use_async else "sync",
        "model_provider": provider,
        "fanout_max_workers": max_workers_setting(),
        "cache_enabled": os.getenv("CACHE_ENABLED", "true").lower() not in {"0", "false", "no"},
        "machine": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "processor": platform.processor() or platform.machine(),
        },
        "cache_state": "controlled via CACHE_ENABLED env (benchmarks run with it off)",
        "n_requests": len(records),
        "n_success": len(successes),
        "error_rate": round(1 - len(successes) / len(records), 3) if records else None,
        "notes": {
            "tokens": "not instrumented in baseline; LLM token/cost capture added in Phase 5",
            "fallback": "GPLACES_API_KEY unset -> place search always uses the Tavily fallback path",
        },
        "latency_total_s": {
            "all": _summarize(totals),
            "success_only": _summarize(success_totals),
        },
        "latency_per_node_s": per_node,
        "records": records,
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{label}_{report['git_sha']}.json"
    out_path.write_text(json.dumps(report, indent=2) + "\n")
    print(f"\nWrote {out_path}")
    print(
        f"success {len(successes)}/{len(records)}  "
        f"total p50={report['latency_total_s']['all']['p50']}s "
        f"p95={report['latency_total_s']['all']['p95']}s"
    )
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", default="baseline", help="report label (baseline|after|smoke)")
    parser.add_argument("--async", dest="use_async", action="store_true", help="use graph.ainvoke")
    parser.add_argument("--limit", type=int, default=None, help="run only the first N requests")
    parser.add_argument("--out-dir", type=Path, default=Path("benchmarks/results"))
    parser.add_argument("--model-provider", default=None, help="override MODEL_PROVIDER")
    args = parser.parse_args()

    provider = args.model_provider or os.getenv("MODEL_PROVIDER", "groq")
    run(args.label, args.use_async, args.limit, args.out_dir, provider)


if __name__ == "__main__":
    main()
