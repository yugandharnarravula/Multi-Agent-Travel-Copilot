from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from agent.graph_builder import GraphBuilder

load_dotenv()

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("atlas_api")

MODEL_PROVIDER = os.getenv("MODEL_PROVIDER", "groq")


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=3)
    duration_days: int = 3
    travel_style: str = "balanced"
    group_type: str = "solo"
    include_budget: bool = True
    include_weather: bool = True


@asynccontextmanager
async def lifespan(app: FastAPI):
    builder = GraphBuilder(model_provider=MODEL_PROVIDER)
    app.state.graph = builder()
    yield


app = FastAPI(title="Atlas API", version="2.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health_check():
    return {
        "status": "ok" if getattr(app.state, "graph", None) else "degraded",
        "model_provider": MODEL_PROVIDER,
        "graph_initialized": bool(getattr(app.state, "graph", None)),
    }


@app.post("/query")
async def query_travel_agent(query: QueryRequest):
    graph = getattr(app.state, "graph", None)
    if graph is None:
        raise HTTPException(status_code=503, detail="Agent graph is not initialized.")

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
        output = graph.invoke(graph_input)
        return output.get("final_payload", {})
    except Exception as exc:
        logger.exception("Failed to process query: %s", exc)
        raise HTTPException(status_code=500, detail="Internal server error while processing query.") from exc
