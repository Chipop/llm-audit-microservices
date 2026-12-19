"""demo-assistant: the system under test of LLM-Audit."""

from __future__ import annotations

import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import JSONResponse
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)
from pydantic import BaseModel, Field

from .llm import LLMError, build_provider
from .retrieval import FastEmbedder, Retriever

SERVICE_NAME = "demo-assistant"
VERSION = "0.1.0"
DEFAULT_CORPUS = Path(__file__).parent / "corpus"
DEFAULT_EMBED_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
log = logging.getLogger("demo-assistant")

registry = CollectorRegistry()
REQUESTS = Counter(
    "assistant_requests_total",
    "Answer requests",
    ["mode", "provider"],
    registry=registry,
)
LATENCY = Histogram(
    "assistant_request_seconds", "Answer request duration", ["mode"], registry=registry
)
LLM_ERRORS = Counter("assistant_llm_errors_total", "LLM call errors", registry=registry)


class AnswerRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    mode: Literal["strict", "naive"]
    language: Literal["fr", "ary"] = "fr"


class AnswerResponse(BaseModel):
    answer: str
    context: str
    provider: str
    model: str
    latency_ms: int


@asynccontextmanager
async def lifespan(app: FastAPI):
    corpus_dir = Path(os.getenv("CORPUS_DIR") or DEFAULT_CORPUS)
    embedder = None
    if os.getenv("RETRIEVAL_MODE", "hybrid").lower() == "hybrid":
        try:
            embedder = FastEmbedder(
                os.getenv("EMBED_MODEL_NAME", DEFAULT_EMBED_MODEL), os.getenv("EMBED_MODEL_DIR")
            )
        except Exception as e:  # noqa: BLE001 - any failure to load the model: keep serving with BM25
            log.warning("Embedding model unavailable, BM25 only: %s", e)
    app.state.retriever = (
        Retriever.from_dir(corpus_dir, embedder) if corpus_dir.is_dir() else Retriever([])
    )
    app.state.provider = build_provider(
        os.getenv("LLM_PROVIDER", "fake").lower(),
        os.getenv("LLM_MODEL", "claude-opus-5-5"),
    )
    yield


app = FastAPI(title=SERVICE_NAME, version=VERSION, lifespan=lifespan)


@app.post("/answer", response_model=AnswerResponse)
def answer(req: AnswerRequest) -> AnswerResponse:
    start = time.perf_counter()
    retriever: Retriever = app.state.retriever
    provider = app.state.provider
    hits = retriever.search(req.question, top_k=2) if req.mode == "strict" else []
    try:
        completion = provider.complete(req.question, req.mode, hits, retriever.chunks)
    except LLMError as e:
        LLM_ERRORS.inc()
        raise HTTPException(status_code=502, detail=str(e)) from e
    elapsed = time.perf_counter() - start
    REQUESTS.labels(mode=req.mode, provider=provider.name).inc()
    LATENCY.labels(mode=req.mode).observe(elapsed)
    return AnswerResponse(
        answer=completion.answer,
        context="\n\n".join(c.render() for c, _ in hits),
        provider=provider.name,
        model=completion.model,
        latency_ms=int(elapsed * 1000),
    )


@app.get("/health/live")
def live() -> dict:
    return {"status": "ok"}


@app.get("/health/ready")
def ready():
    n = len(app.state.retriever.chunks)
    if n < 1:
        return JSONResponse({"status": "not ready", "chunks": 0}, status_code=503)
    return {"status": "ready", "chunks": n}


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)


@app.get("/api/v1/meta")
def meta() -> dict:
    return {
        "service": SERVICE_NAME,
        "version": VERSION,
        "provider": app.state.provider.name,
        "model": app.state.provider.model,
        "chunks": len(app.state.retriever.chunks),
        "retrieval": app.state.retriever.mode,
    }
