"""Replay a persisted run by trace id.

    python -m tools.replay <trace_id>            # show the saved request + plan
    python -m tools.replay <trace_id> --rerun    # re-invoke the graph live

Lets any bad itinerary be inspected and reproduced from what was actually
served.
"""

from __future__ import annotations

import argparse
import json

from dotenv import load_dotenv

from tools import store

load_dotenv()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace_id")
    parser.add_argument("--rerun", action="store_true", help="re-invoke the graph with the saved request")
    args = parser.parse_args()

    run = store.get_run(args.trace_id)
    if not run:
        raise SystemExit(f"no run found for trace_id {args.trace_id}")

    print("=== saved request ===")
    print(json.dumps(run["request"], indent=2))
    print("\n=== saved payload ===")
    print(json.dumps(run["payload"], indent=2)[:4000])

    if args.rerun:
        from agent.graph_builder import GraphBuilder

        print("\n=== re-running graph ===")
        graph = GraphBuilder().build_graph()
        out = graph.invoke({**run["request"], "messages": []})
        print(json.dumps(out.get("final_payload", {}), indent=2)[:4000])


if __name__ == "__main__":
    main()
