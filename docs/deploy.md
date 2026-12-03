# Deployment

Production topology — **nothing runs on localhost**:

```
Streamlit Community Cloud (UI)
        │  HTTPS /query, /query/stream
        ▼
Render web service (FastAPI, Docker)  ──OTLP──▶  Langfuse Cloud (traces)
        │  /metrics (Bearer-protected)
        ▼
Render worker: Grafana Alloy  ──remote_write──▶  Grafana Cloud (metrics)
```

## Backend — Render (`render.yaml`)
- Web service, Docker, health check `/health`, binds `$PORT`.
- `MODEL_PROVIDER=openai` (`gpt-4o-mini`) — reliable, no daily token cap.
- Secrets (`sync: false`) are set in the Render dashboard, never in git:
  the LLM + data-API keys, `CORS_ALLOW_ORIGINS` (= the Streamlit URL),
  `METRICS_AUTH_TOKEN`, and the two `OTEL_EXPORTER_OTLP_*` vars for Langfuse.
- Optional second service (worker): **Grafana Alloy** scrapes `/metrics` and
  `remote_write`s to Grafana Cloud.

## UI — Streamlit Community Cloud
- Entrypoint `app/streamlit_app.py`; deps from the slim `app/requirements.txt`
  (Streamlit Cloud checks the entrypoint dir first).
- Set secret `BACKEND_URL = "https://<your-render-service>.onrender.com"`.

## Traces — Langfuse Cloud
- Set on the backend (verified format):
  - `OTEL_EXPORTER_OTLP_ENDPOINT=https://cloud.langfuse.com/api/public/otel` (EU) or `https://us.cloud.langfuse.com/api/public/otel` (US)
  - `OTEL_EXPORTER_OTLP_HEADERS=Authorization=Basic <base64(pk:sk)>,x-langfuse-ingestion-version=4`
- No code change — the app's OTel exporter reads these env vars.

## Metrics — Grafana Cloud
- Deploy the Alloy worker with `ATLAS_METRICS_TARGET` (backend host),
  `METRICS_AUTH_TOKEN` (matching the backend), and the Grafana Cloud
  `GRAFANA_CLOUD_PROM_{URL,USER,TOKEN}`.
- Import `observability/grafana/dashboards/atlas.json` into Grafana Cloud.

## Verify
`python scripts/smoke_deploy.py https://<backend> --metrics-token <token>` →
checks `/health`, `/ready`, `/metrics`, and one real `/query` (with timing).
