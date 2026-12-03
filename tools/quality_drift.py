"""Compare a recent eval summary against a baseline and flag quality drift.

    python -m tools.quality_drift --baseline evaluation/reports/quality_before/summary.json \
        --recent evaluation/reports/<latest>/summary.json --fail-on-drift

Exits non-zero when a watched metric regresses beyond its threshold, so it can
gate a nightly job.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

# metric -> (direction, threshold). direction=+1 means higher is better.
WATCHED = {
    "task_success_rate": (+1, 0.05),
    "injection_resistance": (+1, 0.05),
    "judge_mean_score": (+1, 0.05),
    "hallucinated_place_rate": (-1, 0.05),
}


def _summary(path: Path) -> dict:
    data = json.loads(path.read_text())
    return data.get("summary", data)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--recent", type=Path, required=True)
    parser.add_argument("--fail-on-drift", action="store_true")
    args = parser.parse_args()

    base, recent = _summary(args.baseline), _summary(args.recent)
    drifted = []
    print(f"{'metric':<28}{'baseline':>12}{'recent':>12}{'delta':>12}")
    for metric, (direction, threshold) in WATCHED.items():
        b, r = base.get(metric), recent.get(metric)
        if not isinstance(b, int | float) or not isinstance(r, int | float):
            continue
        delta = r - b
        print(f"{metric:<28}{b:>12}{r:>12}{round(delta, 4):>12}")
        if direction * delta < -threshold:
            drifted.append(metric)

    if drifted:
        print(f"\nQUALITY DRIFT on: {', '.join(drifted)}")
        if args.fail_on_drift:
            raise SystemExit(1)
    else:
        print("\nNo quality drift beyond thresholds.")


if __name__ == "__main__":
    main()
