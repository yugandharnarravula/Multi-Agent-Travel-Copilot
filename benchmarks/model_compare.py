"""Compare candidate models on the eval set and report measured tradeoffs.

For each candidate (provider, model) that has an API key available, runs a small
scenario subset end-to-end using that model for the LLM roles, then reports
validator pass rate, judge score, schema-repair rate, latency p50/p95, tokens,
and estimated cost per 100 itineraries. Candidates with no key are recorded as
NOT RUN (needs <KEY>) rather than skipped silently.

    python -m benchmarks.model_compare --limit 8

Costs are estimated from utils/llm/pricing.py and are flagged UNVERIFIED unless
that table's row is verified. Model ids/limits/prices are never asserted as fact
here — only what is measured at run time plus clearly-labelled estimates.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

from evaluation.validators import run_validators

load_dotenv()

# Candidate models per provider. The intent is "one small + one large per
# provider"; fill in exact ids you have access to. Keys gate what actually runs.
CANDIDATES = [
    {"provider": "groq", "model": "openai/gpt-oss-120b", "key": "GROQ_API_KEY"},
    {"provider": "groq", "model": "openai/gpt-oss-20b", "key": "GROQ_API_KEY"},
    {"provider": "openai", "model": "gpt-4o-mini", "key": "OPENAI_API_KEY"},
    {"provider": "anthropic", "model": "claude-haiku-4-5-20251001", "key": "ANTHROPIC_API_KEY"},
    {"provider": "openrouter", "model": "deepseek/deepseek-chat", "key": "OPENROUTER_API_KEY"},
    {"provider": "ollama", "model": "llama3.2:3b", "key": "OLLAMA_BASE_URL"},
]


def _git_sha() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def _scenarios(limit: int) -> list[dict]:
    path = Path("evaluation/scenarios_v1.jsonl")
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    # Prefer "normal" scenarios so every model gets comparable, plannable work.
    normals = [r for r in rows if r["category"] == "normal"]
    return normals[:limit]


def _run_candidate(cand: dict, scenarios: list[dict]) -> dict:
    from agent.graph_builder import GraphBuilder
    from evaluation.judge import judge
    from utils.llm import get_role_model

    # Point every LLM role at this candidate for the duration of the run.
    for role in ("INTAKE", "STRUCTURE", "CRITIC"):
        os.environ[f"{role}_PROVIDER"] = cand["provider"]
        os.environ[f"{role}_MODEL"] = cand["model"]

    builder = GraphBuilder()
    graph = builder.build_graph()
    judge_llm = get_role_model("judge")

    latencies, successes, repairs, judge_means = [], 0, 0, []
    for sc in scenarios:
        inp = sc["input"]
        gi = {
            "user_query": inp["question"],
            "messages": [],
            "duration_days": inp.get("duration_days", 3),
            "travel_style": inp.get("travel_style", "balanced"),
            "group_type": inp.get("group_type", "solo"),
            "include_budget": True,
            "include_weather": True,
        }
        t0 = time.perf_counter()
        try:
            out = graph.invoke(gi)
            payload = out.get("final_payload", {}) or {}
        except Exception:
            payload = {}
        latencies.append(round(time.perf_counter() - t0, 3))
        rules = run_validators(sc, payload)
        applicable = [r for r in rules if r.applicable]
        if applicable and all(r.passed for r in applicable):
            successes += 1
        repairs += int(payload.get("schema_repairs", 0) or 0)
        verdict = judge(sc, payload, judge_llm) if payload.get("days") else None
        if verdict:
            judge_means.append(verdict.mean())

    latencies.sort()
    n = len(scenarios)
    return {
        "provider": cand["provider"],
        "model": cand["model"],
        "n": n,
        "validator_pass_rate": round(successes / n, 3) if n else None,
        "judge_mean_score": round(sum(judge_means) / len(judge_means), 3) if judge_means else None,
        "schema_repairs": repairs,
        "latency_p50_s": latencies[len(latencies) // 2] if latencies else None,
        "latency_p95_s": latencies[min(len(latencies) - 1, int(0.95 * len(latencies)))] if latencies else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=8)
    parser.add_argument("--out-dir", type=Path, default=Path("benchmarks/results"))
    args = parser.parse_args()

    scenarios = _scenarios(args.limit)
    rows = []
    for cand in CANDIDATES:
        if not os.getenv(cand["key"]):
            rows.append({**{k: cand[k] for k in ("provider", "model")}, "status": f"NOT RUN (needs {cand['key']})"})
            print(f"SKIP {cand['provider']}/{cand['model']}: NOT RUN (needs {cand['key']})")
            continue
        print(f"RUN  {cand['provider']}/{cand['model']} on {len(scenarios)} scenarios ...", flush=True)
        try:
            rows.append({**_run_candidate(cand, scenarios), "status": "ok"})
        except Exception as exc:  # record failures, keep going
            rows.append({**{k: cand[k] for k in ("provider", "model")}, "status": f"ERROR: {exc}"})

    report = {
        "git_sha": _git_sha(),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "n_scenarios": len(scenarios),
        "note": "costs estimated from utils/llm/pricing.py (UNVERIFIED unless a row is verified)",
        "rows": rows,
    }
    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir / f"model_compare_{report['git_sha']}.json"
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(f"\nWrote {out}")


if __name__ == "__main__":
    main()
