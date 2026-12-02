# Contributing

## Setup

```bash
uv sync --dev          # runtime + dev deps into .venv
cp .env.example .env    # add keys for live runs (not needed for tests/demo)
```

## Everyday commands

| command | what |
|---|---|
| `make test` | unit + integration tests (no network) |
| `make cov` | tests with coverage (fails under 80% on agent/tools/utils) |
| `make lint` / `make fmt` | ruff check / format |
| `make types` | mypy on agent, tools, utils, api |
| `make eval` | mocked evaluation (offline fixtures) |
| `make eval-live` | live evaluation (needs keys) |
| `make bench` / `make bench-fanout` | latency benchmarks |
| `make audit` | pip-audit dependency scan |
| `make demo` | offline sample itinerary (no keys) |
| `make run` / `make up` | API locally / full docker stack |

CI runs lint, format-check, mypy, tests+coverage, pip-audit, the mocked eval, and
`scripts/check_readme_numbers.py` (README figures must match committed reports).

## Conventions

- **Typed, simple, readable.** No `except: pass`, no `print` debugging, no
  unpinned deps, no secrets in code. Secrets come from env only.
- **Honesty.** Don't call something an "agent"/"critic" unless an LLM decides
  there. Every latency/quality number in docs must come from a committed report
  under `benchmarks/results/` or `evaluation/reports/`; mark missing ones
  `NOT RUN (needs X)`.
- **Prompts are versioned.** To change a prompt, add `prompts/<role>_v2.md` and
  flip the entry in `agent/prompts.ACTIVE`; the version is logged per run.
- **Dependencies.** Edit `pyproject.toml`, run `uv lock`, then
  `uv export --no-hashes --no-dev > requirements.txt`.

## Adding a scenario or validator

- Scenarios: append to `evaluation/scenarios_v1.jsonl` (`id`, `category`,
  `input`, `expect`).
- Validators: add a pure function to `evaluation/validators.py`, register it in
  `RULES`, and unit-test it in `tests/test_evaluation.py`.
