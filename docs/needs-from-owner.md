# Things the repo needs from the owner

Everything below is built and ready to run; it is gated only on a value or
resource that must come from you. Each row says what is needed, which phase uses
it, the exact env var / setting, where to get it, and the command to run once
provided. Until then the related result is marked **NOT RUN (needs X)**.

## 1. API keys / env vars

| Need | Phase | Env var | Where to get it | Unlocks | Status |
|------|-------|---------|-----------------|---------|--------|
| Anthropic API key | 2,6 | `ANTHROPIC_API_KEY` | https://console.anthropic.com/settings/keys | Anthropic models in the provider client + model comparison rows | NOT RUN |
| OpenAI API key | 2,6 | `OPENAI_API_KEY` | https://platform.openai.com/api-keys | OpenAI models in provider client + model comparison rows | NOT RUN |
| OpenRouter API key | 2,6 | `OPENROUTER_API_KEY` | https://openrouter.ai/keys | DeepSeek/Gemini/Moonshot via OpenRouter in model comparison | NOT RUN |
| Google Places key (optional) | 2 | `GPLACES_API_KEY` | https://console.cloud.google.com/ (Places API) | Google→Tavily primary path in discovery (currently Tavily-only) | NOT RUN |

Groq, Geoapify, OpenWeatherMap, OpenRouteService, Tavily, ExchangeRate keys are
already present in `.env` and used for live baselines/evals.

> ⚠️ **Groq free tier is capped at 200,000 tokens/day** and was exhausted
> during development. This blocks the full 30-request live benchmark, the live
> eval, and the model comparison until it resets (daily) or you upgrade to a
> paid Groq tier / point a role at another provider. Everything is built and
> tested; it is purely capacity-gated. Commands:
> `make bench` (full 30-request) · `make eval-live` · `python -m benchmarks.model_compare`

Command once added (to `.env`, never the chat):
`make eval-live` · `python -m benchmarks.model_compare`

## 2. Accounts / logins

| Need | Phase | Setting | Where | Unlocks | Status |
|------|-------|---------|-------|---------|--------|
| Langfuse project (optional) | 5 | `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST` | https://cloud.langfuse.com | Hosted LLM trace UI (OTel console export works without it) | NOT RUN |
| Redis (optional) | 2 | `REDIS_URL` | local docker or https://redis.io | Swap the on-disk result cache for Redis | on-disk fallback ACTIVE |
| GitHub repo secrets | 4 | `GROQ_API_KEY` etc. as Actions secrets | repo Settings → Secrets → Actions | Nightly live eval workflow | NOT RUN |

## 3. URLs

| Need | Phase | Setting | Unlocks | Status |
|------|-------|---------|---------|--------|
| Deployed backend URL | 8 | `BACKEND_URL` | README live-demo link | NOT RUN |
| Streamlit Community Cloud / Render deploy | 8 | — | public demo | NOT RUN |

## 4. Hardware / downloads

| Need | Phase | Setting | Where | Unlocks | Status |
|------|-------|---------|-------|---------|--------|
| Ollama running a small model | 6 | `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | https://ollama.com (e.g. `ollama pull llama3.2:3b`) | self-hosted model row in model comparison | NOT RUN (mock server used) |
| sentence-transformers model download | 6 | `HF_EMBED_MODEL` (pinned revision) | auto-downloads from Hugging Face on first run (needs internet) | semantic place dedupe + its eval effect | see phase 6 note |

## 5. Decisions only the owner can make

| Decision | Phase | Default taken | Change by |
|----------|-------|---------------|-----------|
| License | 8 | MIT placeholder added (`LICENSE`) | replace if you prefer Apache-2.0/none |
| Repo name / public-or-private | 8 | unchanged | your call before sharing |
| Resume latency line | 3,8 | will be set to the MEASURED figure, not 61% | — |
