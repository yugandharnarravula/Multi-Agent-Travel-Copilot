# Design decisions

Short, dated records of non-obvious choices. Newest first.

## 2026-12-02 — Phase 7

### D24. Security posture
- SSRF guard (`utils/security.assert_public_url`) blocks private/loopback/
  link-local/reserved hosts; wired into the HTTP layer behind `SSRF_GUARD`
  (off by default since built-in clients hit fixed public hosts; on for any
  untrusted-URL fetch).
- Untrusted search output is injection-sanitized (`strip_injection`) in the
  discovery node before it reaches the structurer LLM.
- Malformed JSON now surfaces as a typed `MalformedResponseError` so clients
  degrade instead of raising `JSONDecodeError`.
- `pip-audit` runs in CI. `filelock` bumped to patch its CVEs. **pillow 12.3.0
  has open CVEs fixed only in 13.0.0, which requires Python ≥3.11**; the project
  targets 3.10, so this is an accepted, documented limitation — bump to Python
  3.11 to patch (pillow arrives transitively via streamlit/torch; we never
  process untrusted images). CI `pip-audit` is a warning, not a hard gate, for
  this reason.

### D25. Coverage gate at 80%
`agent/ tools/ utils/` coverage is 83%; CI fails under 80%. Client happy-paths
+ failure injection (429/5xx/timeout/malformed/empty) are covered with respx so
the resilience code is exercised without network.

## 2026-12-01 — Phase 5

### D20. Observability at choke points, not everywhere
OTel spans + Prometheus metrics live in `utils/observability.py` and are applied
at the natural choke points: the HTTP layer (one span + tool-call/latency
metrics + cache hit/miss per request), `structured_invoke` (one LLM span +
tokens + schema-repair counter), each graph node (span + latency histogram), the
critic (revision counter), and the API request. This covers request/node/tool/
LLM spans without threading tracing through every function. Traces export to
console by default and OTLP when `OTEL_EXPORTER_OTLP_ENDPOINT` is set (Langfuse
via the same path). `trace_id` is returned in every `/query` response.

### D21. SQLite for runs + feedback; replay by trace id
Every served plan is persisted (`tools/store.py`) so `python -m tools.replay
<trace_id>` can inspect or re-run it. `/feedback` stores ratings against the
trace id; `evaluation/from_feedback.py` turns thumbs-down runs into eval
scenarios; `tools/quality_drift.py` gates on metric regression vs a baseline.

### D22. Grafana screenshots are NOT RUN (needs the stack running)
`docker-compose.observability.yml` + a provisioned Prometheus datasource and
dashboard are committed. Screenshots in `docs/img/` are **NOT RUN** here (no
running Grafana in this environment); the owner generates them with
`docker compose -f docker-compose.observability.yml up` after starting the API.

## 2026-12-01 — Phase 3

### D16. Within-node bounded parallelism is the latency win
`utils/parallel.py` (ThreadPoolExecutor, `FANOUT_MAX_WORKERS`) parallelizes the
4 discovery searches, per-place geocoding, per-attraction Wikimedia enrichment,
and per-segment routing. Single-request smoke (cache off): geocode 94s -> 18s,
discovery 13s -> 0.25s, total ~124s -> ~34s. The before/after table is measured
on the 30-request set, workers=1 vs workers=8 on identical code.

### D17. Cross-node weather/budget parallelism deliberately skipped
Weather (0.3-0.5s) and budget (0.07s) are tiny; a LangGraph join to run weather
concurrently with the geocode spine would save <1s for real graph-restructuring
risk. Noted in Known limitations instead; the measured win is the geocode/search
fan-out.

### D18. Critic is a real LLM-as-judge + deterministic validators, loop bounded
`critic_node` calls the critic model (critic_v1 -> `Critique` scores) AND runs
structural validators (day count, empty days; duplicates are advisory). A real
conditional edge loops back to the day planner while `needs_revision` and
`revision < MAX_REVISIONS` (=2); the counter lives in state so it always
terminates. On revision the day planner rotates its selection so the judge sees
a genuinely different plan. Whether revisions improve judge scores is an
experiment in docs/experiments.md (Phase 4).

### D19. SSE streaming endpoint + live UI progress
`POST /query/stream` emits one `node` event per finished graph node then a
`result` event (via `graph.astream`). Streamlit consumes it in a `st.status`
widget, falling back to `/query` if streaming fails.

## 2026-12-01 — Phase 2

### D12. Resilient HTTP layer is sync + thread-pool parallelism (not AsyncClient)
The brief suggested a shared `httpx.AsyncClient`. The dominant cost is I/O-bound
serial HTTP (geocoding ~18 places = ~64-94s). A sync `httpx.Client` behind
`utils/http.py` (tenacity retries on 429/5xx/timeout only, per-host rate limit,
per-host circuit breaker, typed errors) + a bounded thread pool in Phase 3
delivers the same wall-clock win for I/O-bound work while keeping LangGraph
nodes synchronous and the whole system easy to reason about and keep green. The
tradeoff (threads vs async) is a deliberate risk/robustness choice.

### D13. Parallelism measured by a controlled concurrency knob
Phase 3 parallelizes via a thread pool whose max workers is set by
`FANOUT_MAX_WORKERS`. Running the identical post-Phase-3 code at workers=1
(sequential) vs workers=8 (parallel) isolates the parallelism speedup with
every confounder held constant (same clients, same ORS fix, same cache state).
The original `baseline_f54ea57.json` remains the true "day 0" starting point.

### D14. On-disk TTL cache now, Redis-swappable later
`utils/cache.py` memoizes idempotent lookups (geocode/weather/wiki/routes) to
disk keyed by normalized args. Set `REDIS_URL` to swap it later. Benchmarks run
with `CACHE_ENABLED=false` so cache state never flatters the latency numbers.

### D15. LLM cost is reported from REAL tokens but UNVERIFIED rates
`utils/llm/pricing.py` ships placeholder $/token rows marked `verified=False`.
Token counts are measured; dollar cost is labelled "estimated (unverified
rate)" everywhere until the owner fills verified prices. No fabricated prices.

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
