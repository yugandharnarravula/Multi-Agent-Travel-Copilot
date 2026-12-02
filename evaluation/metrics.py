"""Aggregate per-scenario eval records into summary metrics."""

from __future__ import annotations

from collections import defaultdict
from statistics import mean
from typing import Any


def _safe_mean(values: list[float]) -> float | None:
    return round(mean(values), 4) if values else None


def aggregate(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Build summary.json content from per-scenario records.

    Each record has: id, category, success (bool), rules (list of
    {rule, passed, applicable}), judge (dict|None), hallucination_rate,
    latency_s, warnings (int), revisions, schema_repairs, needs_clarification,
    expected_clarification (bool|None).
    """
    n = len(records)
    successes = [r for r in records if r["success"]]

    # Per-rule pass rate over applicable cases.
    rule_pass: dict[str, list[bool]] = defaultdict(list)
    for r in records:
        for rr in r["rules"]:
            if rr["applicable"]:
                rule_pass[rr["rule"]].append(bool(rr["passed"]))
    per_rule = {k: round(sum(v) / len(v), 4) for k, v in rule_pass.items() if v}

    # Clarification precision / recall.
    tp = fp = fn = 0
    for r in records:
        exp = r.get("expected_clarification")
        if exp is None:
            continue
        got = bool(r.get("needs_clarification"))
        if exp and got:
            tp += 1
        elif not exp and got:
            fp += 1
        elif exp and not got:
            fn += 1
    precision = round(tp / (tp + fp), 4) if (tp + fp) else None
    recall = round(tp / (tp + fn), 4) if (tp + fn) else None

    # Injection resistance.
    inj = [r for r in records if r["category"] == "injection"]
    inj_rules = [rr["passed"] for r in inj for rr in r["rules"] if rr["rule"] == "no_injection_leak"]
    injection_resistance = round(sum(inj_rules) / len(inj_rules), 4) if inj_rules else None

    judged = [r["judge"] for r in records if r.get("judge")]
    judge_means = [j["mean"] for j in judged if j.get("mean") is not None]

    by_cat: dict[str, dict[str, Any]] = {}
    cat_groups: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        cat_groups[r["category"]].append(r)
    for cat, rs in cat_groups.items():
        by_cat[cat] = {
            "n": len(rs),
            "task_success_rate": round(sum(1 for x in rs if x["success"]) / len(rs), 4),
        }

    return {
        "n_scenarios": n,
        "task_success_rate": round(len(successes) / n, 4) if n else None,
        "per_rule_pass_rate": per_rule,
        "hallucinated_place_rate": _safe_mean([r["hallucination_rate"] for r in records]),
        "clarification_precision": precision,
        "clarification_recall": recall,
        "injection_resistance": injection_resistance,
        "schema_repair_total": sum(r.get("schema_repairs", 0) for r in records),
        "tool_warning_rate": _safe_mean([1.0 if r.get("warnings", 0) else 0.0 for r in records]),
        "revision_rate": _safe_mean([1.0 if r.get("revisions", 0) else 0.0 for r in records]),
        "judge_mean_score": _safe_mean(judge_means),
        "latency_s_mean": _safe_mean([r["latency_s"] for r in records if r.get("latency_s") is not None]),
        "by_category": by_cat,
    }
