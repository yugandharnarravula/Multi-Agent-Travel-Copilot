"""Versioned prompt registry.

Every LLM node loads its system prompt through :func:`load`, which returns the
text together with a stable version id (e.g. ``intake_v1``). The version is
recorded in state (and later in traces) so any run can be tied back to the exact
prompt that produced it. To ship a new prompt, add ``<role>_v2.md`` and flip the
entry in :data:`ACTIVE`.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from pathlib import Path

_PROMPT_DIR = Path(__file__).resolve().parent.parent / "prompts"

# Active version per logical role.
ACTIVE: dict[str, str] = {
    "intake": "intake_v1",
    "structure": "structure_v1",
    "plan": "plan_v1",
    "critic": "critic_v1",
    "judge": "judge_v1",
}


@dataclass(frozen=True)
class Prompt:
    role: str
    version: str
    text: str


@cache
def _read(version: str) -> str:
    path = _PROMPT_DIR / f"{version}.md"
    if not path.is_file():
        raise FileNotFoundError(f"Prompt file not found: {path}")
    return path.read_text(encoding="utf-8").strip()


def load(role: str) -> Prompt:
    """Return the active prompt for a role, e.g. ``load("intake")``."""
    if role not in ACTIVE:
        raise KeyError(f"Unknown prompt role: {role!r}. Known: {sorted(ACTIVE)}")
    version = ACTIVE[role]
    return Prompt(role=role, version=version, text=_read(version))


def active_versions() -> dict[str, str]:
    """Snapshot of the active version per role, for logging into a run."""
    return dict(ACTIVE)
