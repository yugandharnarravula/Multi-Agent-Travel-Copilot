"""Fail if README performance numbers drift from the committed reports.

Recomputes the headline figures from benchmarks/results/*.json and asserts each
appears verbatim in README.md, so the README can never quote a latency/speedup
that isn't backed by a saved report. Run in CI.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "benchmarks" / "results"


def _load(pattern: str) -> dict:
    matches = sorted(RESULTS.glob(pattern))
    if not matches:
        raise SystemExit(f"missing report: {pattern}")
    return json.loads(matches[-1].read_text())


def main() -> int:
    readme = (ROOT / "README.md").read_text()

    baseline = _load("baseline_*.json")
    after = _load("after_*.json")
    w1 = _load("geocode_fanout_w1_*.json")
    w8 = _load("geocode_fanout_w8_*.json")

    p50 = baseline["latency_total_s"]["all"]["p50"]
    p95 = baseline["latency_total_s"]["all"]["p95"]
    after_p50 = after["latency_total_s"]["all"]["p50"]
    seq = w1["median_s"]
    par = w8["median_s"]
    speedup = seq / par

    # Eval success rates from the committed quality reports.
    qb = json.loads((ROOT / "evaluation/reports/quality_before/summary.json").read_text())["summary"]
    qa = json.loads((ROOT / "evaluation/reports/quality_after/summary.json").read_text())["summary"]
    before_pct = qb["task_success_rate"] * 100
    after_pct = qa["task_success_rate"] * 100

    expected = {
        "baseline p50": f"{p50:.1f}",
        "baseline p95": f"{p95:.1f}",
        "after p50": f"{after_p50:.1f}",
        "geocode sequential median": f"{seq:.1f}",
        "geocode parallel median": f"{par:.1f}",
        "geocode speedup": f"{speedup:.1f}",
        "eval success before": f"{before_pct:.1f}%",
        "eval success after": f"{after_pct:.1f}%",
    }

    missing = [f"{label} ({value})" for label, value in expected.items() if value not in readme]
    if missing:
        print("README is missing / inconsistent with the saved reports for:")
        for m in missing:
            print(f"  - {m}")
        print("\nUpdate README.md to match benchmarks/results/ (do not hand-edit numbers).")
        return 1
    print("README numbers match the committed reports:", expected)
    return 0


if __name__ == "__main__":
    sys.exit(main())
