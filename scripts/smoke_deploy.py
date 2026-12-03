"""Smoke-test a deployed backend over its public URL.

    python scripts/smoke_deploy.py https://your-api.onrender.com
    python scripts/smoke_deploy.py https://your-api.onrender.com --metrics-token <token>

Checks /health, /ready, /metrics (auth), and runs one real /query — reporting
the end-to-end time (the first call also measures cold start) and the trace_id.
Exit code is non-zero if any critical check fails.
"""

from __future__ import annotations

import argparse
import sys
import time

import httpx


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("base_url")
    ap.add_argument("--metrics-token", default="", help="bearer token if /metrics is protected")
    ap.add_argument("--question", default="Plan a 3 day trip to Rome")
    args = ap.parse_args()
    base = args.base_url.rstrip("/")
    ok = True

    def check(name: str, cond: bool, detail: str = "") -> None:
        nonlocal ok
        ok = ok and cond
        print(f"  [{'PASS' if cond else 'FAIL'}] {name}  {detail}")

    # 1. health (first hit = cold start on sleeping hosts)
    t0 = time.time()
    try:
        r = httpx.get(f"{base}/health", timeout=90)
        check("health", r.status_code == 200, f"HTTP {r.status_code}  first-hit {time.time() - t0:.1f}s")
    except Exception as e:
        check("health", False, str(e)[:80])
        return 1

    # 2. ready
    try:
        r = httpx.get(f"{base}/ready", timeout=30)
        check("ready", r.status_code == 200, f"missing_keys={r.json().get('missing_keys')}")
    except Exception as e:
        check("ready", False, str(e)[:80])

    # 3. metrics (respect auth)
    headers = {"Authorization": f"Bearer {args.metrics_token}"} if args.metrics_token else {}
    try:
        r = httpx.get(f"{base}/metrics", headers=headers, timeout=30)
        check("metrics", r.status_code == 200 and "atlas_requests_total" in r.text, f"HTTP {r.status_code}")
    except Exception as e:
        check("metrics", False, str(e)[:80])

    # 4. one real trip
    t0 = time.time()
    try:
        r = httpx.post(f"{base}/query", json={"question": args.question, "duration_days": 3}, timeout=180)
        p = r.json()
        places = sum(len(d.get("items", [])) for d in p.get("days", []))
        check(
            "query",
            r.status_code == 200 and places > 0,
            f"{time.time() - t0:.1f}s  days={len(p.get('days', []))} places={places} trace_id={p.get('trace_id')}",
        )
    except Exception as e:
        check("query", False, str(e)[:80])

    print("\nRESULT:", "ALL PASS ✅" if ok else "FAILURES ❌")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
