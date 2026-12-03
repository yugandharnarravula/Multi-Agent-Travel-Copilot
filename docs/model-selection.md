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

Measured with `benchmarks/model_compare.py` (6 scenarios/model, all LLM roles
pointed at the candidate; judge fixed; `benchmarks/results/model_compare_*.json`):

| provider / model | validator pass | judge score | schema repairs | p50 latency\* |
|---|---|---|---|---|
| groq `openai/gpt-oss-120b` | **1.00** | 0.77 | 1 | 67 s |
| groq `openai/gpt-oss-20b` | 0.33 | 0.46 | **6** | 87 s |
| openai `gpt-4o-mini` | 0.83 | 0.78 | 3 | **11 s** |
| anthropic `claude-haiku-4-5` | **1.00** | **0.80** | **0** | 36 s |
| ollama `llama3.2:3b` | NOT RUN (needs Ollama) | | | |

\* **Latency is cache-confounded** — the first model ran cold (geocoding
counted), later models hit a warm cache, so treat latency as indicative only.
Quality, judge score, and **schema-repair count are the reliable axes**.

### What the data says

- **`gpt-oss-20b` is clearly the weakest**: 0.33 pass, lowest judge, and 6
  schema repairs — a small model struggles with the strict structured output.
- **`claude-haiku-4-5` is the most reliable**: perfect validator pass, best judge
  score, and **0 schema repairs** (cleanest structured output of all).
- **`gpt-4o-mini` is the best latency/quality trade** and the cheapest to run.
- **`gpt-oss-120b`** is high quality but slow on the free tier.

### Recommendation per role (grounded in the above)

Configurable per role via env (`INTAKE_MODEL`, `STRUCTURE_MODEL`, `CRITIC_MODEL`):

- **intake** — `gpt-4o-mini`: the parse task is easy; favor its speed/cost.
- **structure** (hardest step) — `claude-haiku-4-5` or `gpt-oss-120b`: both hit
  1.00 validator pass; Haiku needed 0 repairs, so it is the safest default.
- **critic / judge** — `claude-haiku-4-5` (best, most consistent judge score),
  ideally a *different* family from the planner to reduce self-preference bias.
- **avoid** `gpt-oss-20b` for any structured-output role.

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
