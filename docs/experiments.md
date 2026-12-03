# Experiment log

Each entry: hypothesis → change → metric → result → decision. Entries marked
**NOT RUN** are blocked on the Groq daily token cap (see
`docs/needs-from-owner.md`) and include the exact command to produce the deltas.

## E1. Parallel fan-out vs sequential geocoding ✅ adopted

- **Hypothesis:** the serial per-place geocoding dominates latency; a bounded
  thread pool will cut it roughly to the slowest single call.
- **Change:** `utils/parallel.py` + concurrent geocoding in
  `geocode_and_cluster` (and discovery / enrichment / routing).
- **Metric:** median wall time to geocode a fixed 18-place list, cache off.
- **Result (measured):** 83.8 s (workers=1) → 10.0 s (workers=8) = **8.4×**,
  18/18 resolved both ways. Evidence: `benchmarks/results/geocode_fanout_w*.json`.
- **Decision:** adopt; guard with an overlap test so it can't regress.

## E2. ORS host migration + resilient client vs legacy `requests` ✅ adopted

- **Hypothesis:** routing was fully broken (HTTP 410) and a timeout-only client
  made failures invisible; fixing the host + adding retries/breaker restores
  routing and cuts the day-planner time.
- **Change:** point ORS at `api.heigit.org/openrouteservice`, route all clients
  through `utils/http.py`.
- **Metric:** day_planner node time + routing populated, single Paris request.
- **Result (measured):** day_planner 11.0 s → 2.6 s and route segments now
  populate (0 → non-empty). Evidence: Phase 2 smoke in `docs/decisions.md` D11.
- **Decision:** adopt; make base URL configurable via `ORS_BASE_URL`.

## E3. LLM intake vs regex planner (clarification handling) ✅ adopted

- **Hypothesis:** an LLM intake agent will correctly ask for clarification on
  vague/missing/impossible requests where the regex planner silently guesses.
- **Change:** `intake` node (LLM → `TripRequest` + deterministic guards),
  regex planner kept only as a fallback.
- **Metric:** clarification recall on the `vague` / `missing_info` /
  `impossible` scenarios.
- **Result:** on the offline fixture set, clarification recall = 1.0 and the
  live spot-checks ("somewhere warm" → asks a question; "Porto 2 days" → plans)
  behave correctly (`docs/decisions.md` D9-D10). The regex planner cannot detect
  "somewhere warm" at all (no destination pattern) so it would fabricate a trip.
- **Decision:** adopt LLM intake with regex fallback; `intake_source` is logged
  so the paths can be compared on the full live set.
- **Full live delta — NOT RUN (needs Groq capacity):**
  `python -m evaluation.run --config configs/default.yaml` then compare
  clarification precision/recall across both paths.

## E4. Native structured output + repair vs "STRICT JSON" + regex ✅ adopted

- **Hypothesis:** `with_structured_output(json_schema)` + one repair retry is
  more robust than prompting for JSON and regex-extracting it.
- **Change:** `agent/structured_output.py`; structurer/intake/critic emit
  validated Pydantic models.
- **Result (observed):** live, the intake call for a Paris request failed schema
  validation on attempt 1 (the model echoed the schema description) and the
  single repair retry recovered it — the exact failure the old regex path would
  have silently mangled. Schema-repair count is surfaced in the payload and
  aggregated by the eval.
- **Decision:** adopt; track schema-repair rate as a health metric.

## E5. 30+30 back-to-back live benchmark ❌ failed (kept as a lesson)

- **Hypothesis:** running the 30-request set at workers=1 then workers=8 would
  give a clean before/after latency table.
- **Change:** chained both runs in the background, cache off.
- **Result:** **it failed.** Running ~90 full itineraries in a day exhausted the
  Groq free tier's 200,000 TPD cap; the second run produced 30 *empty* plans
  that the then-weak success criterion (`days > 0`) counted as "success",
  yielding a nonsensical 2.5 s p50. Caught by inspecting `places_resolved`
  (all 0).
- **Decision:** (1) hardened the benchmark so success requires real geocoded
  content, not a day skeleton; (2) measure parallelism with the LLM-free
  `geocode_fanout` microbenchmark (E1) which doesn't consume tokens; (3) recorded
  the token cap as an owner dependency. Lesson: a success metric that doesn't
  check output content will happily reward a broken pipeline.

## E6. Critic revision loop: do revisions improve judge scores? — NOT RUN

- **Hypothesis:** looping back to the day planner (bounded to 2) with a rotated
  selection raises the judge's mean score vs no loop.
- **How to run (needs Groq capacity):** run the eval with `MAX_REVISIONS=0`
  (disable loop) and with the default, then
  `python -m evaluation.compare REPORT_A REPORT_B --fail-on-regression` and read
  the `judge_mean_score` delta.
- **Status:** NOT RUN — the loop is implemented, bounded, and tested; the
  improvement delta is pending live capacity.

## E7. Eval-driven quality fixes ✅ adopted (the headline loop)

- **Hypothesis:** the live eval's failure taxonomy points at real, fixable
  defects rather than noise.
- **Change:** ran the full 62-scenario live eval (OpenAI `gpt-4o-mini`); the
  taxonomy showed `no_duplicate_places` failing on *normal* multi-day trips and
  `places_geocoded` failing on itineraries full of non-point *activities*. Two
  fixes: (1) the day planner never reuses a place across days (empty slot beats a
  duplicate); (2) the geocoded-coverage validator counts only point venues
  (attractions/restaurants), not activities like "walking tour".
- **Metric:** task success rate over the 62 scenarios, before vs after.
- **Result (measured):** **56.5% → 79.0%** (`evaluation/reports/quality_before`
  vs `quality_after`). `normal` 0.52→0.84, `injection` 0.40→1.0, `non_english`
  0.50→1.0; injection resistance and clarification precision/recall held at 1.0.
- **Decision:** adopt both. Remaining weak spots (`nonexistent_place` 0.0,
  `ambiguous` 0.25) are the next iteration — the planner should *clarify* on an
  unresolvable/ambiguous destination instead of planning it.

## E8. Provider-portable structured output ✅ adopted

- **Hypothesis:** one structured-output method won't work across providers.
- **Change:** empirically, Groq `gpt-oss` only accepts `json_schema` (its
  function-calling path needs a forced tool choice) while OpenAI's strict
  `json_schema` rejects optional fields and needs `function_calling`; Anthropic
  rejects an explicit `temperature`. `structured_invoke` now picks the method per
  provider (with fallback) and the factory omits `temperature` for Anthropic.
- **Result (measured, `model_compare`):** all of Groq-120b, gpt-4o-mini, and
  Claude Haiku now return valid structured output (Haiku with **0** schema
  repairs); `gpt-oss-20b` is the outlier at 6 repairs / 0.33 pass.
- **Decision:** adopt; this is the "shipped features across Anthropic/OpenAI/…"
  the role calls for.
