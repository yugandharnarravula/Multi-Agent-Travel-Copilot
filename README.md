# Multi-Agent Travel Copilot

A production-minded, multi-agent trip planner built with **LangGraph + FastAPI +
Streamlit**. LLM agents make the decisions that matter (understanding the
request, structuring messy search results, judging the draft), deterministic
code does the math and geometry, and every external call is wrapped in a
resilient HTTP layer with retries, a circuit breaker, caching, and typed errors.
It is instrumented end-to-end (OpenTelemetry traces + Prometheus metrics), has a
real evaluation pipeline, and the performance claims are backed by committed
benchmark reports — no hand-typed numbers.

> **Demo:** `make demo` prints a planned itinerary offline (recorded fixtures,
> **no API keys needed**). A demo GIF and Grafana screenshots are **NOT RUN** in
> this environment — see `docs/img/README.md` to capture them.

## Quickstart (clean clone, 5 commands, no keys)

```bash
uv sync --dev                      # 1. install (runtime + dev)
make demo                          # 2. offline sample itinerary (no keys)
make test                          # 3. 126 tests, no network
make eval                          # 4. mocked evaluation (offline fixtures)
cp .env.example .env               # 5. add keys, then: make run  (API on :8000)
```

Streamlit UI: `streamlit run app/streamlit_app.py`. Full stack: `make up`.

## Results (measured, linked to the raw reports)

**Latency.** The original code geocoded ~18 places one at a time; Phase 3
parallelizes the independent I/O with a bounded thread pool.

| what | before | after | source |
|---|---|---|---|
| Day-0 full run, 30 trips (p50 / p95) | **101.1 s** / **189.6 s** | see note | [`baseline_f54ea57.json`](benchmarks/results/baseline_f54ea57.json) |
| Geocoding 18 places (median, cache off) | **83.8 s** (sequential) | **10.0 s** (parallel) | [w1](benchmarks/results/geocode_fanout_w1_e04aa48.json) · [w8](benchmarks/results/geocode_fanout_w8_e04aa48.json) |
| → geocoding speedup | | **8.4×** | microbenchmark, 18/18 resolved both |
| Full Paris itinerary, single request | ~124 s | ~34 s | `docs/performance.md` |

The résumé line "p50 18s → 7s, 61%" is **not supported** — the real day-0 p50 is
~101 s. Use the measured figures above. Details + a Mermaid timeline:
[`docs/performance.md`](docs/performance.md).

> The full 30-request *parallel* run and the live quality eval are **NOT RUN**:
> the Groq free tier's 200k-tokens/day cap was exhausted during development. The
> harness and gates exist; see [`docs/needs-from-owner.md`](docs/needs-from-owner.md)
> for the one-line commands to produce them once capacity is available.

**Quality (evaluation pipeline).** 62 scenarios across 9 categories, 10
deterministic validators + an LLM-as-judge. The offline mocked run exercises the
whole pipeline in CI; live task-success / hallucination / injection-resistance
numbers are **NOT RUN (needs Groq capacity)** — `make eval-live`.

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
  provider-agnostic (Groq/OpenAI/Anthropic/OpenRouter/Ollama).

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

- Full parallel-run + live eval + model comparison are **NOT RUN** (Groq daily
  token cap) — capacity-gated, commands provided.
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
