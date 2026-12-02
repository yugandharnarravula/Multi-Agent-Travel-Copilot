"""Turn thumbs-down runs into candidate eval scenarios.

    python -m evaluation.from_feedback --out evaluation/scenarios_from_feedback.jsonl

Reads low-rated runs from the feedback store and emits scenario rows in the same
format as ``scenarios_v1.jsonl`` so real failures feed back into the eval set.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from tools import store


def to_scenarios(max_rating: int = 0) -> list[dict]:
    scenarios = []
    for i, run in enumerate(store.bad_runs(max_rating=max_rating), 1):
        req = run["request"]
        scenarios.append(
            {
                "id": f"feedback-{i:03d}",
                "category": "from_feedback",
                "input": {
                    "question": req.get("question") or req.get("user_query", ""),
                    "duration_days": req.get("duration_days", 3),
                    "travel_style": req.get("travel_style", "balanced"),
                    "group_type": req.get("group_type", "solo"),
                    "include_budget": req.get("include_budget", True),
                    "include_weather": req.get("include_weather", True),
                },
                "expect": {},
                "source_trace_id": run["trace_id"],
                "reported_issue": run.get("issue_type", ""),
                "comment": run.get("comment", ""),
            }
        )
    return scenarios


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("evaluation/scenarios_from_feedback.jsonl"))
    parser.add_argument("--max-rating", type=int, default=0, help="include runs rated <= this")
    args = parser.parse_args()

    scenarios = to_scenarios(args.max_rating)
    args.out.write_text("\n".join(json.dumps(s) for s in scenarios) + ("\n" if scenarios else ""))
    print(f"wrote {len(scenarios)} feedback-derived scenarios to {args.out}")


if __name__ == "__main__":
    main()
