# Grafana Alloy metrics agent (Render worker). Scrapes the backend /metrics and
# remote_writes to Grafana Cloud. Config is env-driven; secrets set in Render.
FROM grafana/alloy:latest

COPY observability/alloy/config.alloy /etc/alloy/config.alloy

CMD ["run", "--server.http.listen-addr=0.0.0.0:12345", "/etc/alloy/config.alloy"]
