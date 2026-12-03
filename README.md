# Multi-Agent Travel Copilot

A production-minded, multi-agent trip planner built with **LangGraph + FastAPI +
Streamlit**. LLM agents make the decisions that matter (understanding the
request, structuring messy search results, judging the draft), deterministic
code does the math and geometry, and every external call is wrapped in a
resilient HTTP layer with retries, a circuit breaker, caching, and typed errors.
It is instrumented end-to-end (OpenTelemetry traces + Prometheus metrics), has a
real evaluation pipeline, and the performance claims are backed by committed
benchmark reports — no hand-typed numbers.

## Live demo

- **App (Streamlit):** https://multi-agent-travel-copilot.streamlit.app
- **API (FastAPI on Render):** https://travel-copilot-api-5n5r.onrender.com — [`/health`](https://travel-copilot-api-5n5r.onrender.com/health), [`/docs`](https://travel-copilot-api-5n5r.onrender.com/docs)

The UI runs on Streamlit Community Cloud and calls the FastAPI backend on Render
(Docker, always-on Starter plan); traces go to Langfuse Cloud. `/metrics` is
Prometheus-exposed (token-protected) and a Grafana Alloy agent config is included
to ship it to Grafana Cloud — provided as a Render worker you can enable
(`render.yaml`), left suspended by default.

> **Offline demo:** `make demo` prints a planned itinerary from recorded fixtures,
> **no API keys needed**.

## Quickstart (clean clone, 5 commands, no keys)

```bash
uv sync --dev                      # 1. install (runtime + dev)
make demo                          # 2. offline sample itinerary (no keys)
make test                          # 3. 121 tests, no network
make eval                          # 4. mocked evaluation (offline fixtures)
cp .env.example .env               # 5. add keys, then: make run  (API on :8000)
```

Streamlit UI: `streamlit run app/streamlit_app.py`. Full stack: `make up`.

## Results (measured, linked to the raw reports)

**Latency.** The original code geocoded ~18 places one at a time; Phase 3
parallelizes the independent I/O with a bounded thread pool.

| what | before | after | source |
|---|---|---|---|
| Day-0 full run, 30 trips (p50 / p95) | **101.1 s** / **189.6 s** | **21.2 s** / **54.5 s** | [baseline](benchmarks/results/baseline_f54ea57.json) · [after](benchmarks/results/after_6538212.json) |
| Geocoding 18 places (median, cache off) | **83.8 s** (sequential) | **10.0 s** (parallel) | [w1](benchmarks/results/geocode_fanout_w1_e04aa48.json) · [w8](benchmarks/results/geocode_fanout_w8_e04aa48.json) |
| → geocoding speedup (isolated) | | **8.4×** | microbenchmark, 18/18 resolved both |

The résumé line "p50 18s → 7s, 61%" is **not supported** — the real day-0 p50 is
~101 s. The honest isolated parallelism win is **8.4× on geocoding** (same
provider/code, only worker count changed); the full-run 101 s → 21 s also folds
in an ORS fix and a Groq→OpenAI switch (see the caveat in
[`docs/performance.md`](docs/performance.md)).

**Quality — live evaluation (62 scenarios, 10 validators + LLM judge).** The
eval surfaced real weaknesses; two targeted fixes (no duplicate places across
days; geocode-only-point-venues) lifted task success **56.5% → 79.0%** — the
"iterate with evals" loop in action:

| metric | before fix | after fix | source |
|---|---|---|---|
| task success rate | 56.5% | **79.0%** | [before](evaluation/reports/quality_before/summary.json) · [after](evaluation/reports/quality_after/summary.json) |
| injection resistance | 1.00 | **1.00** | — |
| clarification precision / recall | 1.0 / 1.0 | **1.0 / 1.0** | — |
| hallucinated-place rate | 0.22 | 0.24 | — |
| LLM judge mean | 0.70 | 0.69 | — |

See [`docs/experiments.md`](docs/experiments.md) and
[`docs/model-selection.md`](docs/model-selection.md) (real 4-model comparison).

## Architecture

```mermaid
flowchart TD
    START([request]) --> intake
    intake["intake (LLM → TripRequest + guards)"] -->|needs clarification| clarify([clarify ⇢ ask user])
    intake -->|ok| discovery
    subgraph fanout[" parallel fan-out (bounded thread pool) "]
      discovery["discovery (4 searches ∥)"]
    end
    discovery --> structurer["structurer (LLM, json_schema + repair)"]
    structurer --> geocode["geocode + cluster (∥ per place)"]
    geocode --> day_planner["day planner (∥ routing)"]
    day_planner --> details["attraction details (∥ Wikipedia)"]
    details --> weather
    weather --> budget
    budget --> critic["critic (LLM judge + validators)"]
    critic -->|needs_revision & < 2| day_planner
    critic -->|ok| finalizer --> END([itinerary])
```

- **Agents (real LLM decisions):** intake, structurer, critic/judge. Routing
  (`intake→clarify`, `critic→day_planner`) are real conditional edges.
- **Deterministic:** geocoding, clustering, routing math, budget. Honest naming —
  nothing is called an "agent" unless an LLM decides there.
- Model-per-role via env (`INTAKE_MODEL`, `STRUCTURE_MODEL`, `CRITIC_MODEL`),
  provider-agnostic (Groq/OpenAI/Anthropic/Ollama).

More: [`docs/architecture.md`](docs/architecture.md).

## Design decisions & tradeoffs

Full log in [`docs/decisions.md`](docs/decisions.md). Highlights:

- **LLM intake over regex** — asks a clarifying question instead of guessing on
  vague/impossible requests; regex kept as a fallback.
- **Provider-native structured output + one repair retry** over "STRICT JSON +
  regex"; schema-repair rate tracked.
- **Thread-pool fan-out** over a full async rewrite — same I/O-bound win, lower
  risk, measured via a controlled worker-count knob.
- **Resilient HTTP** — retries on 429/5xx/timeout only, per-host circuit breaker
  + rate limiting, typed errors, on-disk cache; failures surface as `warnings[]`.
- **Critic loop bounded to 2 revisions**, counter in state so it always
  terminates.

## Evaluation & experiments

- `python -m evaluation.run --mocked` (offline) or `make eval-live`.
- Validators + LLM judge + bootstrap-CI comparison
  (`python -m evaluation.compare A B --fail-on-regression`).
- Experiment log (incl. a documented failure): [`docs/experiments.md`](docs/experiments.md).
- Model comparison: [`docs/model-selection.md`](docs/model-selection.md).

## Observability

OpenTelemetry spans (request, node, tool, LLM) — console by default, OTLP when
`OTEL_EXPORTER_OTLP_ENDPOINT` is set. Prometheus metrics at `/metrics`
(request/node/tool latency, LLM tokens, schema-repairs, critic revisions, cache
hit ratio). `trace_id` in every response. Feedback (`POST /feedback`, Streamlit
👍/👎) → SQLite → replay (`python -m tools.replay <trace_id>`) →
`evaluation/from_feedback.py`. Grafana dashboard provisioned in
`docker-compose.observability.yml` (screenshots NOT RUN — `docs/img/README.md`).

## Known limitations & next steps

- Overall task success is **79%**: `nonexistent_place` (0.0) and `ambiguous`
  (0.25) are the weak spots — the planner should *clarify* on an unresolvable or
  ambiguous destination instead of planning it. Next iteration target.
- Model-comparison latency is cache-confounded (quality/repair metrics are
  clean); self-hosted `ollama` row is **NOT RUN** (needs Ollama running).
- Grafana/trace **screenshots NOT RUN** here (stack verified live) — `docs/img/README.md`.
- Cross-node weather/budget parallelism skipped (sub-second gain; see D17).
- `pillow` has open CVEs fixed only in 13.0.0 (needs Python ≥3.11; project
  targets 3.10) — accepted, documented (D24).
- Semantic place dedup (Hugging Face) is opt-in; cross-lingual merging is weak at
  the default threshold.
- LLM prices in `utils/llm/pricing.py` are UNVERIFIED placeholders — tokens are
  measured, dollar cost is labelled estimated until pinned.

## Tech stack

Python 3.10 · LangGraph · FastAPI · Streamlit · httpx + tenacity · Pydantic v2 ·
OpenTelemetry · Prometheus · sentence-transformers (optional) · Geoapify ·
OpenRouteService · OpenWeatherMap · Wikipedia · Tavily · ExchangeRate.

License: [MIT](LICENSE) (placeholder — change if you prefer).
