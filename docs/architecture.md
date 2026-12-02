# Architecture

## Overview

A LangGraph state machine turns a free-text request into a validated itinerary.
LLM agents make judgement calls; deterministic code does geometry, routing math,
and budget. State is a `TypedDict` (`agent/state.py`); the public response is the
`Itinerary` schema (`agent/schemas.py`).

## Graph (matches `agent/graph_builder.py`)

```
START → intake ─(needs_clarification)→ clarify → END
             └─(ok)→ discovery → structurer → geocode_and_cluster → day_planner
                     → attraction_details → [weather] → [budget] → critic
                                                                     ├─(revise, <2)→ day_planner
                                                                     └─(ok)→ finalizer → END
```

- `weather` / `budget` are conditional on the caller's `include_*` flags
  (real conditional edges, not constants).
- `critic → day_planner` is the bounded revision loop (`MAX_REVISIONS = 2`); the
  counter lives in state so it always terminates. On revision the day planner
  rotates its selection so the judge sees a different plan.

## Nodes

| node | kind | what it does |
|---|---|---|
| intake | **LLM agent** | parse request → `TripRequest`; deterministic guards (destination present, 1–14 days); regex planner fallback |
| clarify | deterministic | terminal: return a question instead of guessing |
| discovery | deterministic (tool I/O) | 4 place searches in parallel (Google→Tavily fallback, cached); injection-sanitized |
| structurer | **LLM agent** | messy text → `StructuredPlaces` via `json_schema` + one repair retry; deterministic post-filter |
| geocode_and_cluster | deterministic | geocode every place in parallel, drop out-of-radius hits |
| day_planner | deterministic | slot places into days; route segments in parallel (ORS) |
| attraction_details | deterministic (tool I/O) | Wikipedia summaries in parallel |
| weather / budget | deterministic | forecast text; style/city-indexed budget + currency |
| critic | **LLM judge + validators** | `Critique` scores + structural checks → `needs_revision` |
| finalizer | deterministic | assemble the `Itinerary` payload (+ warnings, trace_id, prompt versions) |

## Cross-cutting

- **Resilience** (`utils/http.py`): one pooled `httpx.Client`; retries on
  429/5xx/timeout only (tenacity, backoff+jitter); per-host circuit breaker +
  rate limiter; typed errors; malformed JSON → `MalformedResponseError`. On-disk
  TTL cache (`utils/cache.py`, Redis-swappable).
- **Parallelism** (`utils/parallel.py`): bounded thread pool, `FANOUT_MAX_WORKERS`.
- **LLM** (`utils/llm/`): provider-agnostic factory, model-per-role, fallback
  chain, usage tracking, pricing table.
- **Structured output** (`agent/structured_output.py`): `with_structured_output`
  + one repair retry, repair count reported.
- **Prompts** (`agent/prompts.py` + `prompts/*.md`): versioned, logged per run.
- **Observability** (`utils/observability.py`): OTel spans + Prometheus metrics
  at the HTTP/LLM/node/critic/cache choke points; `/metrics`, `trace_id` in
  responses.
- **Persistence** (`tools/store.py`): runs + feedback in SQLite; replay + feedback→eval.

## API (`api/main.py`)

FastAPI, lifespan init, JSON logs, request-id + rate-limit middleware, CORS
allowlist from env, input validation. `/query` (blocking graph via `ainvoke` in
a thread pool), `/query/stream` (SSE node progress), `/health`, `/ready`,
`/metrics`, `/feedback`.
