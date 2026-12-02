# Model selection

**Method.** `benchmarks/model_compare.py` points the LLM roles (intake /
structure / critic) at each candidate model, runs a fixed subset of the eval
scenarios, and records validator pass rate, judge score, schema-repair count,
latency p50/p95, tokens, and estimated cost per 100 itineraries. Candidates
without an API key are reported as **NOT RUN (needs KEY)** rather than skipped.
Costs come from `utils/llm/pricing.py` and are labelled **UNVERIFIED** unless a
row is verified against the provider's pricing page. No model id, limit, or
price is asserted here that wasn't observed at run time.

## Measured so far

| provider | model | status |
|---|---|---|
| groq | openai/gpt-oss-120b | used for all roles in Phases 0-5; works with `json_schema` structured output; occasional schema-repair observed and recovered |
| groq | openai/gpt-oss-20b | NOT RUN |
| openai | gpt-4o-mini | NOT RUN (needs `OPENAI_API_KEY`) |
| anthropic | claude-haiku-4-5 | NOT RUN (needs `ANTHROPIC_API_KEY`) |
| openrouter | deepseek/deepseek-chat | NOT RUN (needs `OPENROUTER_API_KEY`) |
| ollama (self-hosted) | llama3.2:3b | NOT RUN (needs Ollama running) |

> The full cross-model comparison is **NOT RUN**: only a Groq key is available
> and its daily token cap is exhausted (see `docs/needs-from-owner.md`). Run it
> with `python -m benchmarks.model_compare --limit 8` once keys/capacity exist;
> it writes `benchmarks/results/model_compare_<sha>.json`.

## Recommendation per role (to be confirmed by the comparison above)

These are principled starting points, configurable per role via env
(`INTAKE_MODEL`, `STRUCTURE_MODEL`, `PLAN_MODEL`, `CRITIC_MODEL`); the measured
comparison should confirm or override them:

- **intake** — small/fast model. The task (parse → `TripRequest`) is easy; favor
  latency and cost. Candidate: a small hosted model or a self-hosted 3B.
- **structure** — the hardest LLM step (clean messy text into a strict schema);
  favor instruction-following + reliable structured output. Candidate: the
  strongest available (e.g. gpt-oss-120b / a large hosted model).
- **critic (judge)** — mid-size at temperature 0 for calibrated, consistent
  scoring; it should be a *different* family from the planner where possible to
  reduce self-preference bias.

## Self-hosted (Ollama / vLLM)

`docker-compose.selfhosted.yml` runs Ollama (CPU ok, GPU faster). After
`docker compose -f docker-compose.selfhosted.yml up -d` and
`ollama pull llama3.2:3b`, point a role at it:
`STRUCTURE_PROVIDER=ollama STRUCTURE_MODEL=llama3.2:3b`. Tokens/sec, quantization,
and the quality/latency/cost tradeoff vs hosted models are **NOT RUN** here (no
local GPU/Ollama in the build environment); the factory already supports the
provider and a mock OpenAI-compatible server can stand in for CI.

## Hugging Face component (measured)

`utils/embeddings.py` adds optional semantic de-duplication of place names using
`sentence-transformers/all-MiniLM-L6-v2`. Measured on a hand list:

- Input: `["Louvre", "The Louvre Museum", "Musee du Louvre", "Eiffel Tower",
  "Tour Eiffel", "Notre-Dame Cathedral", "Arc de Triomphe"]`
- Exact-match dedup keeps all 7 (no exact duplicates).
- Semantic dedup (threshold 0.82) keeps **5**: it correctly merged the three
  "Louvre" variants into one. It did **not** merge the cross-lingual pair
  "Eiffel Tower" / "Tour Eiffel" at this threshold/model — a real limitation; a
  multilingual embedding model or lower threshold would, at some precision cost.

**Decision:** keep it **opt-in** (`SEMANTIC_DEDUPE=true`): it adds a torch
dependency and ~10 s model load, and its benefit (merging same-language
near-duplicates) is real but narrow. Its effect on end-to-end task success is
**NOT RUN** (Groq capped); pin `HF_EMBED_REVISION` before relying on it.
