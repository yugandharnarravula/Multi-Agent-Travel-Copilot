# Performance

All numbers below come from committed reports under `benchmarks/results/`. None
are estimated. Measured on the development machine (Apple Darwin, Python 3.10),
`model_provider=groq` (`openai/gpt-oss-120b`), cache **off** unless stated.

## Day-0 baseline (original code)

`benchmarks/results/baseline_f54ea57.json` — 30 fixed requests, sequential,
pre-refactor code:

| metric | value |
|---|---|
| total latency p50 | **101.1 s** |
| total latency p95 | 189.6 s |
| total latency mean | 97.7 s |
| requests with real content | 26 / 30 |
| dominant node (geocode_and_cluster) p50 | **64.1 s** (serial per-place geocoding) |
| next (discovery p50 / day_planner p50) | 13.5 s / 11.0 s |

The ~101 s p50 is the honest starting point. **The résumé line "p50 18s → 7s,
61%" is not supported** by any measurement — see the corrected numbers below.

## Parallelism, isolated (LLM-free microbenchmark)

Geocoding ~18 places was the bottleneck. `benchmarks/geocode_fanout.py` times it
through the real Geoapify client, cache off, sequential vs bounded fan-out. This
uses **no LLM tokens**, so it is reproducible regardless of the Groq daily cap
and isolates the parallelism change from LLM/run-to-run noise.

| workers | median wall time (18 places) | resolved | report |
|---|---|---|---|
| 1 (sequential) | **83.8 s** | 18/18 | `benchmarks/results/geocode_fanout_w1_e04aa48.json` |
| 8 (parallel) | **10.0 s** | 18/18 | `benchmarks/results/geocode_fanout_w8_e04aa48.json` |

**Speedup on the dominant stage: 8.4×**, identical resolution quality. The
`test_tasks_overlap_when_parallel` test asserts concurrent tasks overlap in time
so this cannot silently regress to sequential.

## Full pipeline, single request (Paris, 3 days, cache off)

Corroborating end-to-end points (single request each; place counts vary with
LLM run-to-run output):

| stage | code | total | geocode node | places |
|---|---|---|---|---|
| sequential clients (Phase 2) | `9c0e7d8` | ~124 s | 94 s | 15 |
| parallel fan-out (Phase 3) | `e04aa48` | ~34 s | 18 s | 9 |

End-to-end a full itinerary drops from **~124 s to ~34 s (~3.6×)**; the geocode
node specifically from 94 s to 18 s.

## Full 30-request parallel run (measured)

`benchmarks/results/after_6538212.json` — 30 requests, parallel (workers=8),
cache off, **OpenAI `gpt-4o-mini`** (used instead of Groq to avoid the free-tier
daily token cap mid-run):

| metric | day-0 baseline (Groq, sequential) | after (parallel) |
|---|---|---|
| total latency p50 | 101.1 s | **21.2 s** |
| total latency p95 | 189.6 s | **54.5 s** |
| geocode node p50 | 64.1 s | **8.1 s** |
| discovery node p50 | 13.5 s | **0.28 s** |
| success | 26/30 | 27/30 (error 10%) |

**Caveat (read honestly):** baseline and after differ in *three* ways at once —
sequential→parallel, broken→fixed ORS, and Groq→OpenAI. So the ~5× end-to-end
drop is "day-0 vs now", not pure parallelism. The **clean, isolated**
parallelism number is the geocode microbenchmark above (**8.4×**, same provider,
same code, only worker count changed). The after-run's geocode p50 of 8.1 s
(vs 64 s serial) corroborates it. The 3 failed requests were upstream search/geocode
rate-limits on free tiers, recorded honestly as a 10% error rate.

## Parallel graph timeline

```mermaid
gantt
    title Per-request timeline (parallel fan-out)
    dateFormat X
    axisFormat %s
    section Sequential (intake/structure/plan)
    intake            :0, 2
    discovery (4x ∥)  :2, 3
    structurer        :3, 9
    section Fan-out (bounded thread pool)
    geocode place 1   :9, 11
    geocode place 2   :9, 11
    geocode place N   :9, 11
    section Finish
    day_planner (∥ routes) :11, 12
    attraction_details (∥) :11, 14
    critic (LLM judge)     :14, 15
    finalizer              :15, 16
```

Independent work (the 4 discovery searches, per-place geocoding, per-attraction
enrichment, per-segment routing) runs concurrently; the LLM stages
(intake → structurer → critic) remain sequential because they depend on each
other.
