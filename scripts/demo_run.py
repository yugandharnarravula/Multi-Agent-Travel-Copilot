"""Offline demo: show a planned itinerary with NO API keys required.

Reads a recorded fixture payload and prints it, so a reviewer can `make demo`
on a clean clone and immediately see the output shape. Pass --live to plan a
real trip instead (needs keys).

    python scripts/demo_run.py
    python scripts/demo_run.py --live "Plan a 3 day trip to Lisbon"
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent.parent / "evaluation" / "fixtures" / "runs.jsonl"


def _load_fixture(scenario_id: str) -> dict:
    for line in FIXTURES.read_text().splitlines():
        if line.strip():
            row = json.loads(line)
            if row["id"] == scenario_id:
                return row["payload"]
    raise SystemExit(f"fixture {scenario_id} not found")


def _print_itinerary(payload: dict) -> None:
    print(f"\n=== {payload.get('trip_title')} ===")
    print(f"Destination: {payload.get('destination')}  Days: {payload.get('duration_days')}")
    if payload.get("warnings"):
        print("Warnings:")
        for w in payload["warnings"]:
            print(f"  - {w}")
    for day in payload.get("days", []):
        print(f"\nDay {day['day']}: {day.get('title', '')}")
        for item in day.get("items", []):
            where = f"  ({item['lat']:.3f}, {item['lon']:.3f})" if item.get("lat") is not None else ""
            print(f"  [{item.get('slot', ''):<12}] {item['type']:<10} {item['name']}{where}")
    if payload.get("budget"):
        print(f"\nBudget: {payload['budget'].splitlines()[0] if payload['budget'] else ''}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live",
        nargs="?",
        const="Plan a 3 day trip to Lisbon",
        default=None,
        help="plan a real trip (needs keys); optional query string",
    )
    parser.add_argument("--fixture", default="normal-01", help="fixture scenario id to display offline")
    args = parser.parse_args()

    if args.live is None:
        print("(offline demo — using a recorded fixture; run with --live and keys for a real plan)")
        _print_itinerary(_load_fixture(args.fixture))
        return

    from dotenv import load_dotenv

    load_dotenv()
    from agent.graph_builder import GraphBuilder

    graph = GraphBuilder().build_graph()
    out = graph.invoke({"user_query": args.live, "duration_days": 3, "include_weather": True, "include_budget": True})
    _print_itinerary(out.get("final_payload", {}))


if __name__ == "__main__":
    main()
