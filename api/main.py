"""FastAPI entrypoint for the travel-planning agent.

Hardening: lifespan init, JSON logs, request-id middleware, a simple in-memory
per-IP rate limit, CORS allowlist from env, input validation, a consistent error
schema, and non-blocking execution (``graph.ainvoke`` runs sync nodes in a
thread pool so the event loop is never blocked).
"""

from __future__ import annotations

import json
import logging
import os
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from agent.graph_builder import GraphBuilder
from utils.http import get_http
from utils.logging_config import configure_logging

load_dotenv()
configure_logging()
logger = logging.getLogger("atlas_api")

MODEL_PROVIDER = os.getenv("MODEL_PROVIDER", "groq")
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ALLOW_ORIGINS", "http://localhost:8501").split(",") if o.strip()]
RATE_LIMIT = int(os.getenv("RATE_LIMIT_PER_MIN", "30"))

# Dependencies whose keys gate a working plan (checked by /ready).
_REQUIRED_KEYS = ["GEOAPIFY_API_KEY", "OPENROUTESERVICE_API_KEY", "OPENWEATHERMAP_API_KEY"]


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=2000)
    duration_days: int = Field(default=3, ge=1, le=14)
    travel_style: str = Field(default="balanced", max_length=40)
    group_type: str = Field(default="solo", max_length=40)
    include_budget: bool = True
    include_weather: bool = True


@asynccontextmanager
async def lifespan(app: FastAPI):
    builder = GraphBuilder(model_provider=MODEL_PROVIDER)
    app.state.graph = builder()
    logger.info("startup complete", extra={"model_provider": MODEL_PROVIDER})
    try:
        yield
    finally:
        get_http().close()


app = FastAPI(title="Atlas API", version="3.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# Simple in-memory sliding-window rate limiter (per client IP).
_hits: dict[str, deque[float]] = defaultdict(deque)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
    request.state.request_id = request_id

    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    window = _hits[client_ip]
    while window and now - window[0] > 60:
        window.popleft()
    if len(window) >= RATE_LIMIT:
        return JSONResponse(
            status_code=429,
            content={"error": "rate_limited", "detail": "Too many requests", "request_id": request_id},
            headers={"X-Request-ID": request_id},
        )
    window.append(now)

    start = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    logger.info(
        "request",
        extra={
            "request_id": request_id,
            "path": request.url.path,
            "status": response.status_code,
            "latency_ms": round((time.perf_counter() - start) * 1000, 1),
        },
    )
    return response


@app.get("/health")
async def health_check():
    """Liveness: is the process up and the graph built?"""
    return {
        "status": "ok" if getattr(app.state, "graph", None) else "degraded",
        "model_provider": MODEL_PROVIDER,
        "graph_initialized": bool(getattr(app.state, "graph", None)),
    }


@app.get("/ready")
async def readiness_check():
    """Readiness: graph built AND required dependency keys present."""
    missing = [k for k in _REQUIRED_KEYS if not os.getenv(k)]
    ready = bool(getattr(app.state, "graph", None)) and not missing
    return JSONResponse(
        status_code=200 if ready else 503,
        content={"ready": ready, "missing_keys": missing},
    )


@app.post("/query")
async def query_travel_agent(query: QueryRequest, request: Request):
    request_id = getattr(request.state, "request_id", uuid.uuid4().hex)
    graph = getattr(app.state, "graph", None)
    if graph is None:
        return JSONResponse(
            status_code=503,
            content={"error": "not_ready", "detail": "Agent graph is not initialized.", "request_id": request_id},
        )

    graph_input = {
        "user_query": query.question,
        "messages": [],
        "duration_days": query.duration_days,
        "travel_style": query.travel_style,
        "group_type": query.group_type,
        "include_budget": query.include_budget,
        "include_weather": query.include_weather,
    }

    try:
        # ainvoke runs sync nodes in a thread pool -> never blocks the loop.
        output = await graph.ainvoke(graph_input)
    except Exception:
        logger.exception("query failed", extra={"request_id": request_id})
        return JSONResponse(
            status_code=500,
            content={"error": "internal_error", "detail": "Failed to process query.", "request_id": request_id},
        )

    payload = output.get("final_payload", {}) or {}
    payload.setdefault("request_id", request_id)
    return payload


@app.post("/query/stream")
async def query_travel_agent_stream(query: QueryRequest, request: Request):
    """Server-Sent Events: emit a `node` event as each graph node finishes, then
    a final `result` event with the payload. Lets the UI show live progress."""
    request_id = getattr(request.state, "request_id", uuid.uuid4().hex)
    graph = getattr(app.state, "graph", None)
    graph_input = {
        "user_query": query.question,
        "messages": [],
        "duration_days": query.duration_days,
        "travel_style": query.travel_style,
        "group_type": query.group_type,
        "include_budget": query.include_budget,
        "include_weather": query.include_weather,
    }

    async def event_stream():
        if graph is None:
            yield _sse("error", {"detail": "graph not initialized", "request_id": request_id})
            return
        final_payload: dict = {}
        try:
            async for update in graph.astream(graph_input, stream_mode="updates"):
                for node_name, node_state in update.items():
                    yield _sse("node", {"node": node_name, "request_id": request_id})
                    if isinstance(node_state, dict) and node_state.get("final_payload"):
                        final_payload = node_state["final_payload"]
        except Exception:
            logger.exception("stream failed", extra={"request_id": request_id})
            yield _sse("error", {"detail": "internal_error", "request_id": request_id})
            return
        final_payload.setdefault("request_id", request_id)
        yield _sse("result", final_payload)

    return StreamingResponse(event_stream(), media_type="text/event-stream")


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"
