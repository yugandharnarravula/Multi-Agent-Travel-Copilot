"""Observability: OpenTelemetry spans + Prometheus metrics.

One module owns tracer/meter setup so the rest of the code just calls
``span(...)`` and the metric helpers. Traces export to the console by default
and to an OTLP endpoint when ``OTEL_EXPORTER_OTLP_ENDPOINT`` is set (optional
Langfuse via the same OTLP path). Metrics are exposed at ``/metrics``.
"""

from __future__ import annotations

import contextlib
import logging
import os
from collections.abc import Iterator

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
from prometheus_client import CollectorRegistry, Counter, Histogram

logger = logging.getLogger(__name__)

_INITIALIZED = False
REGISTRY = CollectorRegistry()

# ---- Prometheus metrics ----
REQUESTS = Counter("atlas_requests_total", "API requests", ["route", "status"], registry=REGISTRY)
REQUEST_LATENCY = Histogram("atlas_request_latency_seconds", "API request latency", ["route"], registry=REGISTRY)
NODE_LATENCY = Histogram("atlas_node_latency_seconds", "Graph node latency", ["node"], registry=REGISTRY)
TOOL_CALLS = Counter("atlas_tool_calls_total", "External tool calls", ["host", "outcome"], registry=REGISTRY)
TOOL_LATENCY = Histogram("atlas_tool_latency_seconds", "External tool latency", ["host"], registry=REGISTRY)
LLM_CALLS = Counter("atlas_llm_calls_total", "LLM calls", ["model", "outcome"], registry=REGISTRY)
LLM_TOKENS = Counter("atlas_llm_tokens_total", "LLM tokens", ["model", "kind"], registry=REGISTRY)
SCHEMA_REPAIRS = Counter("atlas_schema_repairs_total", "Structured-output repair retries", registry=REGISTRY)
CRITIC_REVISIONS = Counter("atlas_critic_revisions_total", "Critic revision loops", registry=REGISTRY)
CACHE_LOOKUPS = Counter("atlas_cache_lookups_total", "Result-cache lookups", ["result"], registry=REGISTRY)


def init_observability(service_name: str = "atlas-api") -> None:
    global _INITIALIZED
    if _INITIALIZED:
        return
    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))

    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    if endpoint:
        try:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

            provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
            logger.info("OTLP span export enabled", extra={"endpoint": endpoint})
        except Exception as exc:  # noqa: BLE001
            logger.warning("OTLP exporter unavailable, using console: %s", exc)
            provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
    elif os.getenv("OTEL_CONSOLE", "false").lower() in {"1", "true", "yes"}:
        provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))

    trace.set_tracer_provider(provider)
    _INITIALIZED = True


def tracer():
    return trace.get_tracer("atlas")


@contextlib.contextmanager
def span(name: str, **attrs) -> Iterator[trace.Span]:
    with tracer().start_as_current_span(name) as sp:
        for k, v in attrs.items():
            if v is not None:
                sp.set_attribute(k, v)
        yield sp


def current_trace_id() -> str | None:
    ctx = trace.get_current_span().get_span_context()
    if ctx and ctx.trace_id:
        return format(ctx.trace_id, "032x")
    return None
