"""Critic node: LLM-as-judge + deterministic validators.

Makes a genuine LLM-driven quality judgement (critic_v1 prompt -> Critique
scores) AND runs deterministic checks (requested day count, duplicate places,
empty days). If either flags a concrete problem, the graph loops back to the
day planner with feedback, bounded to MAX_REVISIONS. The revision counter lives
in state so the loop always terminates.
"""

from __future__ import annotations

import logging

from langchain_core.messages import HumanMessage, SystemMessage

from agent.prompts import load as load_prompt
from agent.schemas import Critique
from agent.state import AtlasState
from agent.structured_output import structured_invoke

logger = logging.getLogger(__name__)

MAX_REVISIONS = 2
# An LLM revision request is only honored when some dimension scores below this.
REVISE_SCORE = 0.5


def _hard_issues(state: AtlasState) -> list[str]:
    """Structural problems that justify looping back to the day planner."""
    issues: list[str] = []
    day_plans = state.get("day_plans", [])
    requested = int(state.get("duration_days", len(day_plans)) or len(day_plans))

    if not day_plans:
        return ["no day plans were produced"]
    if len(day_plans) != requested:
        issues.append(f"expected {requested} days but got {len(day_plans)}")
    for day in day_plans:
        if not day.get("items"):
            issues.append(f"day {day.get('day')} has no items")
    return issues


def _soft_issues(state: AtlasState) -> list[str]:
    """Advisory quality notes (reported but do not force a revision)."""
    issues: list[str] = []
    seen: set[str] = set()
    for day in state.get("day_plans", []):
        for item in day.get("items", []):
            n = item["name"].lower()
            if n in seen:
                issues.append(f"duplicate place across days: {n}")
            seen.add(n)
    return issues


def _summary(state: AtlasState) -> str:
    lines = [
        f"Destination: {state.get('destination')}",
        f"Style: {state.get('travel_style')}  Group: {state.get('group_type')}  Goals: {state.get('goals')}",
        f"Requested days: {state.get('duration_days')}",
    ]
    for day in state.get("day_plans", []):
        names = ", ".join(i["name"] for i in day.get("items", []))
        lines.append(f"Day {day.get('day')}: {names}")
    return "\n".join(lines)


def critic_node_factory(llm):
    prompt = load_prompt("critic")

    def node(state: AtlasState) -> AtlasState:
        revision = int(state.get("revision", 0))
        hard_issues = _hard_issues(state)
        soft_issues = _soft_issues(state)

        result = structured_invoke(
            llm,
            Critique,
            [SystemMessage(content=prompt.text), HumanMessage(content=_summary(state))],
        )

        prompt_versions = dict(state.get("prompt_versions", {}))
        prompt_versions["critic"] = prompt.version
        repairs = int(state.get("schema_repairs", 0)) + result.repairs

        if result.failed or result.value is None:
            scores: dict[str, float] = {}
            llm_issues: list[str] = []
            llm_needs = False
        else:
            crit: Critique = result.value  # type: ignore[assignment]
            scores = crit.scores
            llm_issues = crit.issues
            llm_needs = crit.needs_revision

        issues = list(dict.fromkeys([*hard_issues, *soft_issues, *llm_issues]))
        # Honor an LLM revision request only when a dimension is actually
        # failing (score < REVISE_SCORE), as the critic_v1 prompt instructs.
        # Enforcing it in code stops over-eager models from looping on a
        # good-enough plan. Hard structural issues always trigger a revision.
        low_score = any(v < REVISE_SCORE for v in scores.values()) if scores else False
        want_revision = bool(hard_issues) or (llm_needs and low_score)
        can_revise = want_revision and revision < MAX_REVISIONS
        if can_revise:
            from utils.observability import CRITIC_REVISIONS

            CRITIC_REVISIONS.inc()

        return {
            "critique": "; ".join(issues) if issues else "Good enough to finalize",
            "critique_scores": scores,
            "revision_issues": issues,
            "approved": not can_revise,
            "needs_revision": can_revise,
            "revision": revision + (1 if can_revise else 0),
            "prompt_versions": prompt_versions,
            "schema_repairs": repairs,
        }

    return node
