# Screenshots

**NOT RUN** in the build environment (no running Grafana/browser). To generate:

1. Start the API: `make run` (or `make up`).
2. Start the observability stack:
   `docker compose -f docker-compose.observability.yml up`
3. Open Grafana at http://localhost:3000 (anonymous admin) — the "Atlas Travel
   Copilot" dashboard is provisioned automatically.
4. Drive some traffic (`make demo` or the Streamlit UI), then capture:
   - `grafana-overview.png` — the dashboard with request/node/tool panels
   - `trace-view.png` — a trace in your OTLP backend (if configured)

Reference these from the README once captured.
