"""Evaluation runner.

    python -m evaluation.run --config configs/default.yaml --out evaluation/reports/<id>/
    python -m evaluation.run --mocked        # offline, uses recorded fixtures (CI)

Live mode runs the real graph against every scenario (with fault injection for
``api_failure`` cases), applies deterministic validators + the LLM judge, and
writes results.jsonl, summary.json and report.md. Mocked mode replays recorded
fixtures so the pipeline runs in CI with no keys or network.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

from agent.prompts import active_versions
from evaluation.judge import deterministic_hallucination_rate, judge
from evaluation.metrics import aggregate
from evaluation.validators import run_validators

load_dotenv()

FIXTURES = Path("evaluation/fixtures/runs.jsonl")


def _git_sha() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def _load_scenarios(path: Path, limit: int | None) -> list[dict]:
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    return rows[:limit] if limit else rows


@contextlib.contextmanager
def _inject_fault(builder, fault: str | None):
    """Temporarily break a dependency to exercise graceful degradation."""
    if not fault:
        yield
        return
    patched: list[tuple[Any, str, Any]] = []

    def patch(obj, attr, value):
        patched.append((obj, attr, getattr(obj, attr)))
        setattr(obj, attr, value)

    try:
        if fault == "weather_down":
            svc = builder.weather_tools.weather_service
            patch(svc, "get_current_weather", lambda *a, **k: {})
            patch(svc, "get_forecast_weather", lambda *a, **k: {})
        elif fault == "geocoder_429":
            patch(builder.geo_client, "geocode_place", lambda *a, **k: None)
        elif fault == "search_down":
            patch(builder.place_tools.tavily_client, "_run_search", lambda *a, **k: "")
        elif fault == "currency_down":

            def _boom(*a, **k):
                raise RuntimeError("currency down")

            patch(builder.currency_tools.currency_service, "convert", _boom)
        yield
    finally:
        for obj, attr, original in patched:
            setattr(obj, attr, original)


def _graph_input(scenario: dict) -> dict:
    inp = scenario["input"]
    return {
        "user_query": inp["question"],
        "messages": [],
        "duration_days": inp.get("duration_days", 3),
        "travel_style": inp.get("travel_style", "balanced"),
        "group_type": inp.get("group_type", "solo"),
        "include_budget": inp.get("include_budget", True),
        "include_weather": inp.get("include_weather", True),
    }


def _evaluate(scenario: dict, payload: dict, judge_verdict: dict | None, latency_s: float | None) -> dict:
    rules = [rr.__dict__ for rr in run_validators(scenario, payload)]
    applicable = [r for r in rules if r["applicable"]]
    success = all(r["passed"] for r in applicable) if applicable else bool(payload)
    expect = scenario.get("expect", {})
    return {
        "id": scenario["id"],
        "category": scenario["category"],
        "success": success,
        "rules": rules,
        "judge": judge_verdict,
        "hallucination_rate": deterministic_hallucination_rate(payload),
        "latency_s": round(latency_s, 3) if latency_s is not None else None,
        "warnings": len(payload.get("warnings", []) or []),
        "revisions": int(payload.get("revisions", 0) or 0),
        "schema_repairs": int(payload.get("schema_repairs", 0) or 0),
        "needs_clarification": bool(payload.get("needs_clarification")),
        "expected_clarification": expect.get("needs_clarification"),
    }


def _run_live(scenarios: list[dict], cfg: dict) -> list[dict]:
    from agent.graph_builder import GraphBuilder
    from utils.llm import get_role_model

    builder = GraphBuilder()
    graph = builder.build_graph()
    judge_llm = get_role_model("judge")

    records = []
    for i, sc in enumerate(scenarios, 1):
        print(f"[{i}/{len(scenarios)}] {sc['id']} ...", flush=True)
        t0 = time.perf_counter()
        try:
            with _inject_fault(builder, sc.get("fault")):
                out = graph.invoke(_graph_input(sc))
            payload = out.get("final_payload", {}) or {}
        except Exception as exc:  # record, never abort the whole run
            print(f"    ERROR {exc}", flush=True)
            payload = {}
        latency = time.perf_counter() - t0
        verdict = judge(sc, payload, judge_llm) if payload else None
        vdict = {**verdict.model_dump(), "mean": verdict.mean()} if verdict else None
        records.append(_evaluate(sc, payload, vdict, latency))
    return records


def _run_mocked(scenarios: list[dict]) -> list[dict]:
    if not FIXTURES.is_file():
        raise SystemExit(f"fixtures not found: {FIXTURES} (run live once to record them)")
    fixtures = {}
    for line in FIXTURES.read_text().splitlines():
        if line.strip():
            row = json.loads(line)
            fixtures[row["id"]] = row
    records = []
    for sc in scenarios:
        fx = fixtures.get(sc["id"])
        if not fx:
            continue
        records.append(_evaluate(sc, fx["payload"], fx.get("judge"), fx.get("latency_s")))
    return records


def _report_md(summary: dict, records: list[dict], meta: dict) -> str:
    lines = ["# Evaluation report", ""]
    lines.append(f"- git sha: `{meta['git_sha']}`  mode: `{meta['mode']}`  scenarios: {summary['n_scenarios']}")
    lines.append(f"- prompt versions: `{meta['prompt_versions']}`  seed: {meta['seed']}")
    lines.append(f"- timestamp: {meta['timestamp_utc']}")
    lines.append("")
    lines.append("## Headline metrics\n")
    lines.append("| metric | value |\n|---|---|")
    for k in [
        "task_success_rate",
        "hallucinated_place_rate",
        "clarification_precision",
        "clarification_recall",
        "injection_resistance",
        "schema_repair_total",
        "tool_warning_rate",
        "revision_rate",
        "judge_mean_score",
        "latency_s_mean",
    ]:
        lines.append(f"| {k} | {summary.get(k)} |")
    lines.append("\n## Validator pass rate (per rule)\n")
    lines.append("| rule | pass rate |\n|---|---|")
    for rule, rate in sorted(summary["per_rule_pass_rate"].items()):
        lines.append(f"| {rule} | {rate} |")
    lines.append("\n## By category\n")
    lines.append("| category | n | task success |\n|---|---|---|")
    for cat, v in sorted(summary["by_category"].items()):
        lines.append(f"| {cat} | {v['n']} | {v['task_success_rate']} |")

    worst = sorted(
        records, key=lambda r: sum(1 for x in r["rules"] if x["applicable"] and not x["passed"]), reverse=True
    )
    lines.append("\n## Worst 10 cases\n")
    lines.append("| id | category | failed rules |\n|---|---|---|")
    for r in worst[:10]:
        failed = [x["rule"] for x in r["rules"] if x["applicable"] and not x["passed"]]
        lines.append(f"| {r['id']} | {r['category']} | {', '.join(failed) or '-'} |")

    taxonomy: dict[str, int] = {}
    for r in records:
        for x in r["rules"]:
            if x["applicable"] and not x["passed"]:
                taxonomy[x["rule"]] = taxonomy.get(x["rule"], 0) + 1
    lines.append("\n## Failure taxonomy\n")
    lines.append("| rule | failures |\n|---|---|")
    for rule, cnt in sorted(taxonomy.items(), key=lambda kv: -kv[1]):
        lines.append(f"| {rule} | {cnt} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/default.yaml"))
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--mocked", action="store_true", help="offline run using recorded fixtures")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    cfg = yaml.safe_load(args.config.read_text()) if args.config.is_file() else {}
    scenarios = _load_scenarios(Path(cfg.get("scenarios", "evaluation/scenarios_v1.jsonl")), args.limit)

    records = _run_mocked(scenarios) if args.mocked else _run_live(scenarios, cfg)
    summary = aggregate(records)

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = (
        args.out or Path(cfg.get("out_dir", "evaluation/reports")) / f"{'mock' if args.mocked else 'live'}_{run_id}"
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    meta = {
        "git_sha": _git_sha(),
        "mode": "mocked" if args.mocked else "live",
        "prompt_versions": active_versions(),
        "seed": cfg.get("seed"),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }

    (out_dir / "results.jsonl").write_text("\n".join(json.dumps(r) for r in records) + "\n")
    (out_dir / "summary.json").write_text(json.dumps({"meta": meta, "summary": summary}, indent=2) + "\n")
    (out_dir / "report.md").write_text(_report_md(summary, records, meta))

    print(f"\nWrote {out_dir}")
    print(f"task_success_rate={summary['task_success_rate']}  judge_mean={summary['judge_mean_score']}")


if __name__ == "__main__":
    main()
