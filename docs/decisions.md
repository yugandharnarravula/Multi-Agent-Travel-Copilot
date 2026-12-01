# Design decisions

Short, dated records of non-obvious choices. Newest first.

## 2026-12-01 — Phase 1

### D8. Structured output via `with_structured_output(method="json_schema")`
Verified live that `gpt-oss-120b` on Groq supports json-schema structured
output. The structurer now emits a validated `StructuredPlaces` object instead
of "STRICT JSON + regex extract". A shared helper (`agent/structured_output.py`)
does ONE repair retry that feeds the validation error back, and reports the
repair count so we can track a schema-repair rate. The deterministic cleanup
moved verbatim into the tested `agent/validators.py`.

### D9. Intake agent replaces the keyword supervisor and regex planner
A single `intake` LLM node parses the request into a typed `TripRequest`
(including `missing_info` + a clarification question). Deterministic guards then
enforce planability (destination present, 1..14 days) regardless of what the LLM
says. The old regex `planner` is kept and used as a fallback when the LLM call
fails (`intake_source` records which path ran, so Phase 4 can compare them). The
keyword `supervisor` had no fallback value and was deleted (no dead code).

### D10. Clarification is a real graph branch, not a guess
`intake` routes to a terminal `clarify` node via a real conditional edge when
the request isn't plannable. The API returns `needs_clarification=true` + a
question (HTTP 200, additive fields) instead of inventing a destination. Route
plan now honors the caller's `include_weather` / `include_budget` opt-outs.

### D11. OpenRouteService base URL is deprecated (root cause of the 410s)
The 410s seen in the baseline are ORS returning a "Deprecated HeiGIT API URL"
page from `api.openrouteservice.org`. This is a real upstream break, not our
bug. Fix deferred to Phase 2 (reliability/clients). For the Phase 3 before/after
latency comparison the ORS behavior is held constant so it can't confound the
parallelism number; if ORS is fixed, that is reported as a separate line item.

## 2026-12-01 — Phase 0

### D1. Work on `upgrade/production-agent`, never push to `main`
All production-hardening work happens on one feature branch with small commits
and a single PR carrying a before/after table. Keeps `main` shippable and makes
the whole upgrade reviewable as one diff.

### D2. Groq model is `openai/gpt-oss-120b`, not `llama-3.3-70b-versatile`
The configured `llama-3.3-70b-versatile` returns HTTP 404 `model_not_found` for
the provided key. `GET https://api.groq.com/openai/v1/models` (run 2026-12-01)
shows this key can only access `openai/gpt-oss-120b`, `openai/gpt-oss-20b`,
`qwen/qwen3.8-27b` (plus audio/guard models). Chose `gpt-oss-120b` as the most
capable usable chat model. All baseline numbers are measured with it; model
choice is revisited with data in Phase 6.

### D3. `requirements.txt` is a fully-resolved pin generated from `uv.lock`
`pyproject.toml` + `uv.lock` are the source of truth. `requirements.txt` is a
reproducible, fully-transitive pin produced by `uv export --no-hashes --no-dev`
so Docker/CI installs are deterministic. It carries a "do not edit by hand"
header.

### D4. pytest config lives in `pytest.ini` (not `pyproject.toml`)
Spec asked for `pytest.ini` explicitly. Kept all pytest config there and removed
the `[tool.pytest.ini_options]` block from `pyproject.toml` to avoid two
sources of truth. Ruff/mypy config stays in `pyproject.toml`.

### D5. One benchmark script serves both "before" and "after"
`benchmarks/latency_baseline.py` runs the fixed 30-request dataset against
whatever the current code does and writes `benchmarks/results/<label>_<sha>.json`.
Per-node timing is captured by wrapping each node callable (handles sync and
async). Phase 3 re-runs the identical script with `--label after` on the same
machine and dataset, so the comparison is apples-to-apples. No latency numbers
are hard-coded anywhere; every figure traces to a committed report.

### D6. Characterization tests pin current behavior before refactor
Added tests that assert the *existing* regex planner, keyword supervisor,
field-existence critic, finalizer payload shape, and structurer cleanup. These
are deliberately "this is what it does today" tests so Phase 1's switch to LLM
agents (with regex kept as fallback) is a visible, intentional change rather
than a silent regression.

### D7. Honest baseline: the 61% / 18s→7s resume claim is NOT yet supported
A single live smoke run measured ~153s total, of which ~136s is serial
geocoding in `geocode_and_cluster`. The real baseline p50 is far above the
claimed 18s. The current code has no parallelism to attribute a speedup to, so
the 61% figure is not used anywhere. The corrected figure will come from the
Phase 3 before/after reports.
