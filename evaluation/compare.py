"""Compare two eval runs with a bootstrap confidence interval.

    python -m evaluation.compare A_DIR B_DIR --fail-on-regression

Reports deltas for the headline metrics and a 95% bootstrap CI on the change in
task success rate (B - A). Exits non-zero when ``--fail-on-regression`` is set
and B is worse than A beyond the threshold (point delta below -threshold or the
CI's upper bound below 0).
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path


def _load(dir_: Path) -> tuple[dict, dict[str, bool]]:
    summary = json.loads((dir_ / "summary.json").read_text())["summary"]
    success = {}
    for line in (dir_ / "results.jsonl").read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            success[r["id"]] = bool(r["success"])
    return summary, success


def _bootstrap_ci(a: dict[str, bool], b: dict[str, bool], seed: int, n: int = 2000) -> tuple[float, float, float]:
    ids = sorted(set(a) & set(b))
    diffs = [(1.0 if b[i] else 0.0) - (1.0 if a[i] else 0.0) for i in ids]
    if not diffs:
        return 0.0, 0.0, 0.0
    rng = random.Random(seed)
    means = []
    k = len(diffs)
    for _ in range(n):
        sample = [diffs[rng.randrange(k)] for _ in range(k)]
        means.append(sum(sample) / k)
    means.sort()
    point = sum(diffs) / k
    lo = means[int(0.025 * n)]
    hi = means[int(0.975 * n) - 1]
    return round(point, 4), round(lo, 4), round(hi, 4)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("a", type=Path, help="baseline run dir")
    parser.add_argument("b", type=Path, help="candidate run dir")
    parser.add_argument("--fail-on-regression", action="store_true")
    parser.add_argument("--threshold", type=float, default=0.05)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()

    sa, succ_a = _load(args.a)
    sb, succ_b = _load(args.b)

    print(f"{'metric':<28}{'A':>12}{'B':>12}{'delta':>12}")
    for key in [
        "task_success_rate",
        "hallucinated_place_rate",
        "injection_resistance",
        "judge_mean_score",
        "latency_s_mean",
        "schema_repair_total",
    ]:
        va, vb = sa.get(key), sb.get(key)
        delta = round(vb - va, 4) if isinstance(va, int | float) and isinstance(vb, int | float) else "-"
        print(f"{key:<28}{str(va):>12}{str(vb):>12}{str(delta):>12}")

    point, lo, hi = _bootstrap_ci(succ_a, succ_b, args.seed)
    print(f"\ntask_success_rate delta (B-A): {point}  95% CI [{lo}, {hi}]")

    if args.fail_on_regression:
        regressed = point < -args.threshold or hi < 0
        if regressed:
            print("REGRESSION: candidate is worse beyond threshold.")
            raise SystemExit(1)
        print("OK: no significant regression.")


if __name__ == "__main__":
    main()
