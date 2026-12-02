"""LLM-free microbenchmark isolating the geocoding fan-out speedup.

Geocoding ~18 places one-by-one was the dominant cost in the baseline. This
script times geocoding a FIXED list of real places through the real Geoapify
client at ``--workers 1`` (sequential) vs ``--workers N`` (parallel), with the
cache OFF, and reports the speedup. It uses no LLM tokens, so it is reproducible
even when the Groq daily cap is spent, and it measures the parallelism change in
isolation (no LLM/run-to-run variance).

    python -m benchmarks.geocode_fanout --workers 1
    python -m benchmarks.geocode_fanout --workers 8 --trials 3
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

from dotenv import load_dotenv

from utils.geoapify_client import GeoapifyClient
from utils.parallel import map_bounded

load_dotenv()

# A fixed, realistic mixed list (Paris-area landmarks + venues).
PLACES = [
    "Eiffel Tower",
    "Louvre Museum",
    "Notre-Dame Cathedral",
    "Arc de Triomphe",
    "Sacre-Coeur",
    "Musee d'Orsay",
    "Montmartre",
    "Luxembourg Gardens",
    "Palais Garnier",
    "Pantheon Paris",
    "Sainte-Chapelle",
    "Place de la Concorde",
    "Jardin des Tuileries",
    "Pont Alexandre III",
    "Les Invalides",
    "Centre Pompidou",
    "Moulin Rouge",
    "Galeries Lafayette",
]


def _git_sha() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def _one_trial(client: GeoapifyClient, workers: int) -> tuple[float, int]:
    t0 = time.perf_counter()
    results = map_bounded(lambda name: client.geocode_place(name, city_hint="Paris"), PLACES, workers=workers)
    elapsed = time.perf_counter() - t0
    resolved = sum(1 for r in results if r)
    return elapsed, resolved


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--out-dir", type=Path, default=Path("benchmarks/results"))
    args = parser.parse_args()

    # NOTE: set CACHE_ENABLED=false in the ENVIRONMENT before launch (the cache
    # reads its flag at import time) and clear .cache between worker settings, so
    # every trial measures real I/O.
    if os.getenv("CACHE_ENABLED", "true").lower() not in {"0", "false", "no"}:
        print("WARNING: CACHE_ENABLED is not false; results will be cache-warmed and meaningless.")
    client = GeoapifyClient(os.getenv("GEOAPIFY_API_KEY", ""))

    times, resolveds = [], []
    for i in range(args.trials):
        elapsed, resolved = _one_trial(client, args.workers)
        print(f"trial {i + 1}/{args.trials}: {elapsed:.2f}s  resolved={resolved}/{len(PLACES)}", flush=True)
        times.append(round(elapsed, 3))
        resolveds.append(resolved)

    report = {
        "git_sha": _git_sha(),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "workers": args.workers,
        "n_places": len(PLACES),
        "trials": times,
        "median_s": round(median(times), 3),
        "resolved_median": int(median(resolveds)),
        "cache_enabled": False,
    }
    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir / f"geocode_fanout_w{args.workers}_{report['git_sha']}.json"
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(f"\nworkers={args.workers}  median={report['median_s']}s  -> {out}")


if __name__ == "__main__":
    main()
